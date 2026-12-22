"""
Импорт выпущенных пакетов ФТС в БД CRM.

Поддерживается:
  * одиночный XML (ESADout_CU, DTSout_CU, KTSout_CU, ESADoutP, GTDoutCustomsMark);
  * ZIP с любым набором указанных файлов;
  * контейнер ED_Container с вложенными DocBody.

Повторный импорт того же документа создаёт НОВУЮ ВЕРСИЮ (parent/version),
существующие записи не перезаписываются.
"""
from __future__ import annotations

import io
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.files.base import ContentFile
from django.db import transaction
from lxml import etree

from crm.models import Company
from ..models import Declaration, DeclarationDocument, DeclarationItem, CustomsDocument
from .ns import NS, ROOT_KINDS
from .schema import validate


@dataclass
class ImportReport:
    created: list[str] = field(default_factory=list)
    released: list[str] = field(default_factory=list)
    documents: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        parts = []
        if self.created:
            parts.append("создано версий: " + ", ".join(self.created))
        if self.released:
            parts.append("отмечены как выпущенные: " + ", ".join(self.released))
        if self.documents:
            parts.append("документов пакета: " + ", ".join(self.documents))
        if self.warnings:
            parts.append("предупреждения: " + "; ".join(self.warnings))
        if self.errors:
            parts.append("ОШИБКИ: " + "; ".join(self.errors))
        return ". ".join(parts) or "Пакет не содержит поддерживаемых документов."


# ─────────────────────────────────────────────────────────────
# Универсальные helpers для XML ФТС (не зависят от префиксов)
# ─────────────────────────────────────────────────────────────

def _local(el: etree._Element) -> str:
    return etree.QName(el).localname


def _children(el: etree._Element | None, local: str) -> list[etree._Element]:
    if el is None:
        return []
    return [c for c in el if isinstance(c.tag, str) and _local(c) == local]


def _child(el: etree._Element | None, local: str) -> etree._Element | None:
    found = _children(el, local)
    return found[0] if found else None


def _deep(el: etree._Element | None, *path: str) -> etree._Element | None:
    cur = el
    for name in path:
        cur = _child(cur, name)
        if cur is None:
            return None
    return cur


def _val(el: etree._Element | None) -> str | None:
    if el is None:
        return None
    text = (el.text or "").strip()
    return text or None


def _value(el: etree._Element | None, *path: str) -> str | None:
    return _val(_deep(el, *path))


def _all_values(el: etree._Element | None, parent: str, tag: str) -> list[str]:
    node = _child(el, parent)
    return [v for v in (_val(c) for c in _children(node, tag)) if v]


def _dec(value: str | None, default: Any = 0) -> Decimal:
    if not value:
        return Decimal(str(default))
    try:
        return Decimal(value.replace(" ", "").replace(",", "."))
    except InvalidOperation:
        return Decimal(str(default))


def _int(value: str | None, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    from django.conf import settings
    from django.utils import timezone
    if settings.USE_TZ and timezone.is_naive(parsed):
        return timezone.make_aware(parsed)
    return parsed


GTD_BLOCKS = {
    'GTDID', 'GTDNumber', 'GtdRegistryNumber', 'DeclRegNumber',
    'KDTRegNumber', 'RequestNumber', 'DTNumber',
}


def _gtd_info(root: etree._Element) -> dict[str, Any]:
    """Находит реквизиты ГТД в любом блоке документа (GTDID, DeclRegNumber и т.д.)."""
    for el in root.iter():
        if not isinstance(el.tag, str) or _local(el) not in GTD_BLOCKS:
            continue
        # Важно: «GTDNumber» встречается и как обычное поле внутри графы 44 —
        # берём только контейнеры с дочерним элементом GTDNumber.
        number = _val(_child(el, 'GTDNumber'))
        if number:
            return {
                'gtd_number': number,
                'gtd_date': _date(_val(_child(el, 'RegistrationDate'))),
                'customs_code': _val(_child(el, 'CustomsCode')) or '',
            }
    return {}


def _company(inn: str | None, name: str | None) -> Company | None:
    if inn:
        found = Company.objects.filter(inn=inn).first()
        if found:
            return found
    if name:
        return Company.objects.filter(name__iexact=name).first() or Company.objects.filter(
            name__icontains=name[:60]
        ).first()
    return None


def _party(el: etree._Element | None) -> tuple[Company | None, str | None]:
    """Возвращает (компания, текстовое название) для блока субъекта."""
    if el is None:
        return None, None
    name = _value(el, "OrganizationName")
    inn = _value(el, "RFOrganizationFeatures", "INN")
    return _company(inn, name), name


# ─────────────────────────────────────────────────────────────
# Разбор одного документа
# ─────────────────────────────────────────────────────────────

def _parse_dt(root: etree._Element) -> dict[str, Any]:
    shipment = _child(root, "ESADout_CUGoodsShipment")
    doc_id = _val(_child(root, "DocumentID"))

    procedure = _val(_child(root, "CustomsProcedure")) or ""
    mode = _val(_child(root, "CustomsModeCode")) or ""
    sign = _val(_child(root, "ElectronicDocumentSign")) or ""
    decl_type = " ".join(p for p in (procedure, mode, sign) if p)

    declarant_el = _child(shipment, "ESADout_CUDeclarant")
    declarant_company, declarant_name = _party(declarant_el)
    sender_company, sender_name = _party(_child(shipment, "ESADout_CUConsignor"))
    receiver_company, receiver_name = _party(_child(shipment, "ESADout_CUConsignee"))

    consignment = _child(shipment, "ESADout_CUConsigment")
    contract = _child(shipment, "ESADout_CUMainContractTerms")
    location = _child(shipment, "ESADout_CUGoodsLocation")
    container_flag = _value(consignment, "ContainerIndicator")

    origin_code = _value(shipment, "OriginCountryCode") or _value(shipment, "OriginCountryName")

    items: list[dict[str, Any]] = []
    for goods in _children(shipment, "ESADout_CUGoods"):
        descriptions = [v for v in (_val(c) for c in _children(goods, "GoodsDescription")) if v]
        group_desc = _value(goods, "GoodsGroupDescription", "GoodsDescription")
        if group_desc and group_desc not in descriptions:
            descriptions.append(group_desc)
        qty_el = _deep(goods, "GoodsGroupDescription", "GoodsGroupInformation", "GoodsGroupQuantity")
        item = {
            "item_number": _int(_value(goods, "GoodsNumeric"), 1),
            "description": " ".join(descriptions)[:2000],
            "tnved_code": _value(goods, "GoodsTNVEDCode") or "",
            "country_origin": _value(goods, "OriginCountryCode") or origin_code or "",
            "gross_weight": _dec(_value(goods, "GrossWeightQuantity")),
            "net_weight": _dec(_value(goods, "NetWeightQuantity")),
            "price": _dec(_value(goods, "InvoicedCost")),
            "customs_value": _dec(_value(goods, "CustomsCost")),
            "stat_value": _dec(_value(goods, "StatisticalCost")),
            "preferences": _value(goods, "Preferencii", "CustomsDuty") or "",
            "mos_code": _value(goods, "CustomsCostCorrectMethod") or "",
            "procedure": _value(goods, "ESADCustomsProcedure", "MainCustomsModeCode") or mode,
            "quantity": _dec(_val(_child(qty_el, "GoodsQuantity")) if qty_el is not None else None),
            "unit": _value(goods, "SupplementaryGoodsQuantity", "MeasureUnitQualifierName")
                    or (_val(_child(qty_el, "MeasureUnitQualifierName")) if qty_el is not None else None)
                    or "",
            "documents": [],
        }
        for doc in _children(goods, "ESADout_CUPresentedDocument"):
            item["documents"].append({
                "doc_code": _value(doc, "PresentedDocumentModeCode") or "",
                "name": _value(doc, "PrDocumentName") or "",
                "number": _value(doc, "PrDocumentNumber") or "",
                "date": _date(_value(doc, "PrDocumentDate")),
            })
        items.append(item)

    gtd = _gtd_info(root)
    return {
        "kind": "dt",
        "document_id": doc_id,
        "ref_document_id": _val(_child(root, "RefDocumentID")),
        "gtd_number": gtd.get("gtd_number") or "",
        "gtd_date": gtd.get("gtd_date"),
        "customs_code": gtd.get("customs_code") or "",
        "edoc_code": _value(root, "EECEDocHeaderAddInfo", "EDocCode") or "R.036",
        "edoc_datetime": _datetime(_value(root, "EECEDocHeaderAddInfo", "EDocDateTime")),
        "declaration_type": decl_type,
        "reference_number": _val(_child(root, "DeclarationKind")) or "",
        "sender": sender_company,
        "sender_name": sender_name,
        "receiver": receiver_company,
        "receiver_name": receiver_name,
        "declarant_company": declarant_company,
        "declarant_info": declarant_name or "",
        "total_goods": _int(_value(shipment, "TotalGoodsNumber"), len(items)),
        "total_places": _int(_value(shipment, "TotalPackageNumber")),
        "total_customs_value": _dec(_value(shipment, "TotalCustCost")),
        "country_origin": origin_code or "",
        "country_departure": _value(consignment, "DispatchCountryCode")
                             or _value(consignment, "DispatchCountryName") or "",
        "country_destination": _value(consignment, "DestinationCountryCode")
                               or _value(consignment, "DestinationCountryName") or "",
        "containers": "1" if container_flag in ("1", "true", "True") else "",
        "transport_mode_border": _value(consignment, "ESADout_CUBorderTransport", "TransportModeCode") or "",
        "transport_at_border": _value(consignment, "ESADout_CUBorderTransport", "TransportIdentifier") or "",
        "customs_office": _value(location, "CustomsOffice") or "",
        "goods_location": _value(contract, "CUESADDeliveryTerms", "DeliveryPlace")
                          or _value(location, "LocationName") or "",
        "invoice_currency": _value(contract, "ContractCurrencyCode") or "",
        "invoice_amount": _dec(_value(contract, "TotalInvoiceAmount")),
        "currency_rate": _dec(_value(contract, "ContractCurrencyRate")),
        "trade_country": _value(contract, "TradeCountryCode") or "",
        "deal_character": _value(contract, "DealNatureCode") or "",
        "delivery_terms": _value(contract, "CUESADDeliveryTerms", "DeliveryTermsStringCode") or "",
        "place_and_date": _value(root, "FilledPerson", "SigningDetails", "SigningDate") or "",
        "items": items,
    }


def _parse_mark(root: etree._Element) -> dict[str, Any]:
    resolution = _child(root, "GTDOutResolution")
    gtdid = _child(root, "GTDID")
    marks = _children(root, "GTDOutCommonMark")
    descriptions = " | ".join(
        v for v in (_value(m, "MarkDescription") for m in marks) if v
    )
    return {
        "kind": "mark",
        "document_id": _val(_child(root, "DocumentID")),
        "gtd_document_id": _val(_child(root, "GTDDocumentID")),
        "decision_code": _value(resolution, "DecisionCode") or "",
        "release_date": _date(_value(resolution, "DateInf")),
        "gtd_number": _value(gtdid, "GTDNumber") or "",
        "gtd_date": _date(_value(gtdid, "RegistrationDate")),
        "customs_code": _value(gtdid, "CustomsCode") or "",
        "description": descriptions[:2000],
    }


# ─────────────────────────────────────────────────────────────
# Сохранение в БД
# ─────────────────────────────────────────────────────────────

def _find_declaration(document_id: str | None, gtd_number: str | None = None,
                      ref_document_id: str | None = None) -> Declaration | None:
    qs = Declaration.objects.all()
    for value in (document_id, ref_document_id):
        if not value:
            continue
        for field in ('source_document_id', 'document_id', 'ref_document_id'):
            found = qs.filter(**{field: value}).order_by('-version').first()
            if found:
                return found
    if gtd_number:
        return qs.filter(gtd_number=gtd_number).order_by('-version').first()
    return None


def _save_source(instance, filename: str, xml_bytes: bytes, field_name: str,
                 report: ImportReport) -> None:
    try:
        getattr(instance, field_name).save(filename, ContentFile(xml_bytes), save=False)
    except Exception as exc:  # MEDIA_ROOT может быть не настроен — не блокируем импорт
        report.warnings.append(f"не удалось сохранить файл {filename}: {exc}")


@transaction.atomic
def _store_dt(data: dict[str, Any], xml_bytes: bytes, filename: str,
              report: ImportReport, user=None, parent: Declaration | None = None) -> Declaration:
    doc_id = data.get("document_id")
    if parent is None:
        parent = _find_declaration(doc_id, data.get("gtd_number"))
    version = (parent.version + 1) if parent else 1

    decl = Declaration(
        parent=parent,
        version=version,
        deal=parent.deal if parent else None,
        status='filed',
        document_kind='dt',
        document_id=doc_id or '',
        source_document_id=doc_id or '',
        ref_document_id=data.get('ref_document_id') or '',
        edoc_code=data.get("edoc_code") or 'R.036',
        edoc_datetime=data.get("edoc_datetime"),
        declaration_type=data.get("declaration_type") or '',
        reference_number=data.get("reference_number") or '',
        sender=data.get("sender"),
        receiver=data.get("receiver"),
        declarant_company=data.get("declarant_company"),
        declarant_info=data.get("declarant_info") or '',
        declarant=user,
        total_goods=data.get("total_goods") or 0,
        total_places=data.get("total_places") or 0,
        total_customs_value=data.get("total_customs_value") or 0,
        country_origin=data.get("country_origin") or '',
        country_departure=data.get("country_departure") or '',
        country_destination=data.get("country_destination") or '',
        containers=data.get("containers") or '',
        transport_mode_border=data.get("transport_mode_border") or '',
        transport_at_border=data.get("transport_at_border") or '',
        customs_office=data.get("customs_office") or '',
        goods_location=data.get("goods_location") or '',
        invoice_currency=data.get("invoice_currency") or '',
        invoice_amount=data.get("invoice_amount") or 0,
        currency_rate=data.get("currency_rate") or 0,
        trade_country=data.get("trade_country") or '',
        deal_character=data.get("deal_character") or '',
        delivery_terms=data.get("delivery_terms") or '',
        place_and_date=data.get("place_and_date") or '',
        gtd_number=data.get("gtd_number") or '',
        gtd_date=data.get("gtd_date"),
        customs_code=data.get("customs_code") or '',
    )
    if data.get("sender") is None and data.get("sender_name"):
        decl.service_notes = f"Отправитель (гр. 2): {data['sender_name']}"
    if data.get("receiver") is None and data.get("receiver_name"):
        line = f"Получатель (гр. 8): {data['receiver_name']}"
        decl.service_notes = (decl.service_notes + "\n" + line).strip()

    # Индекс импортированной версии: по DocumentID, с нарастающим суффиксом
    stem = f"ДТ-{(doc_id or uuid.uuid4().hex)[:8]}"
    candidate = f"{stem}-v{version}" if parent else stem
    counter = 1
    while Declaration.objects.filter(index=candidate).exists():
        counter += 1
        candidate = f"{stem}-v{version}-{counter}" if parent else f"{stem}-{counter}"
    decl.index = candidate

    _save_source(decl, filename, xml_bytes, 'source_file', report)
    decl.save()
    if user:
        decl.access_users.add(user)

    for raw in data.get("items", []):
        item = DeclarationItem.objects.create(
            declaration=decl,
            item_number=raw.get("item_number") or 1,
            description=raw.get("description") or '',
            tnved_code=raw.get("tnved_code") or '',
            country_origin=raw.get("country_origin") or '',
            gross_weight=raw.get("gross_weight") or 0,
            net_weight=raw.get("net_weight") or 0,
            price=raw.get("price") or 0,
            customs_value=raw.get("customs_value") or 0,
            stat_value=raw.get("stat_value") or 0,
            preferences=raw.get("preferences") or '',
            mos_code=raw.get("mos_code") or '',
            procedure=raw.get("procedure") or '',
            quantity=raw.get("quantity") or 0,
            unit=raw.get("unit") or '',
        )
        for doc in raw.get("documents", []):
            DeclarationDocument.objects.create(
                declaration=decl,
                related_item=item,
                doc_code=doc.get("doc_code") or '',
                name=doc.get("name") or '',
                number=doc.get("number") or '',
                date=doc.get("date"),
            )

    report.created.append(decl.index)
    return decl


def _store_mark(data: dict[str, Any], xml_bytes: bytes, filename: str,
                report: ImportReport, fallback: Declaration | None = None) -> Declaration | None:
    gtd_number = data.get("gtd_number") or ''
    decl = _find_declaration(data.get("gtd_document_id"), gtd_number)
    if decl is None and fallback is not None:
        decl = fallback
    if decl is None:
        report.errors.append(
            f"Маркер выпуска ГТД №{gtd_number or '?'} не найден в базе — "
            "загрузите сначала саму ДТ"
        )
        return None

    decl.status = 'released'
    decl.gtd_number = gtd_number or decl.gtd_number
    decl.gtd_date = data.get("gtd_date") or decl.gtd_date
    decl.customs_code = data.get("customs_code") or decl.customs_code
    if not decl.source_document_id and data.get("gtd_document_id"):
        decl.source_document_id = data["gtd_document_id"]
    note = f"Решение: {data.get('decision_code')} от {data.get('release_date')}"
    if data.get("description"):
        note += f". {data['description']}"
    decl.completion_info = (decl.completion_info + "\n" + note).strip()[:2000]
    decl.save()
    _store_customs_doc(decl, 'mark', data.get("document_id"),
                       data.get("document_mode_id", '1006078E'),
                       xml_bytes, filename, report)
    report.released.append(decl.index)
    return decl


def _store_customs_doc(decl: Declaration, kind: str, document_id: str | None,
                       mode_id: str | None, xml_bytes: bytes, filename: str,
                       report: ImportReport) -> CustomsDocument:
    doc = CustomsDocument(
        declaration=decl,
        kind=kind,
        document_id=document_id or '',
        document_mode_id=mode_id or '',
        raw_xml=xml_bytes.decode('utf-8', errors='replace')[:2_000_000],
    )
    _save_source(doc, filename, xml_bytes, 'xml_file', report)
    doc.save()
    report.documents.append(f"{doc.get_kind_display()} → {decl.index}")
    return doc


# ─────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────

def _iter_xml_files(payload: bytes, filename: str):
    """Воздаёт (xml_bytes, filename) для XML, ZIP и ED_Container."""
    lower = filename.lower()
    if lower.endswith('.zip') or payload[:2] == b'PK':
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            for name in archive.namelist():
                if name.lower().endswith('.xml'):
                    yield archive.read(name), name
        return

    root = etree.fromstring(payload)
    if _local(root) == 'ED_Container':
        for body in root.iter():
            if isinstance(body.tag, str) and _local(body) == 'DocBody':
                for inner in body:
                    if isinstance(inner.tag, str):
                        yield etree.tostring(inner, encoding='UTF-8', xml_declaration=True), filename
        return
    yield payload, filename


@transaction.atomic
def import_packet(payload: bytes, filename: str = 'packet.xml', user=None) -> ImportReport:
    """Разбирает и сохраняет пакет ФТС. Возвращает отчёт с результатами."""
    report = ImportReport()
    try:
        files = list(_iter_xml_files(payload, filename))
    except Exception as exc:
        report.errors.append(f"Не удалось прочитать пакет: {exc}")
        return report

    # Сначала ДТ, затем остальные документы и маркер выпуска
    parsed: list[tuple[str, etree._Element, bytes, str]] = []
    for xml_bytes, name in files:
        try:
            root = etree.fromstring(xml_bytes)
        except etree.XMLSyntaxError as exc:
            report.errors.append(f"{name}: некорректный XML ({exc})")
            continue
        kind = ROOT_KINDS.get(_local(root))
        if not kind:
            continue
        if kind == 'container':
            continue
        schema_file = {
            'dt': 'ESADout_CU.xsd', 'dts': 'DTSout_CU.xsd',
            'kts': 'KTSout_CU.xsd', 'kdt': 'KDTout_CU.xsd',
            'mark': 'GTDoutCustomsMark.xsd', 'decision': 'DeclChangeDecision.xsd',
            'permit': 'PermitChangeData.xsd',
        }.get(kind)
        if schema_file:
            try:
                ok, errs = validate(xml_bytes, schema_file)
                if not ok:
                    report.warnings.append(f"{name}: XSD-валидация: {errs[0] if errs else 'ошибка'}")
            except Exception as exc:
                report.warnings.append(f"{name}: не удалось проверить XSD: {exc}")
        parsed.append((kind, root, xml_bytes, name))

    order = {'dt': 0, 'dts': 1, 'kts': 1, 'kdt': 1, 'pi': 1,
             'permit': 1, 'decision': 1, 'mark': 2}
    parsed.sort(key=lambda row: order.get(row[0], 9))

    last_declaration: Declaration | None = None
    for kind, root, xml_bytes, name in parsed:
        try:
            if kind == 'dt':
                data = _parse_dt(root)
                last_declaration = _store_dt(data, xml_bytes, name, report, user=user)
            elif kind == 'mark':
                data = _parse_mark(root)
                _store_mark(data, xml_bytes, name, report, fallback=last_declaration)
            else:
                doc_id = _val(_child(root, 'DocumentID'))
                ref_id = _val(_child(root, 'RefDocumentID'))
                gtd = _gtd_info(root)
                # DTS ссылается на ДТ через GTDDocumentID, KTS — через DTDocumentID,
                # КДТ/решения — через номер ГТД в блоках GtdRegistryNumber/DeclRegNumber.
                dt_link = (ref_id or _val(_child(root, 'GTDDocumentID'))
                           or _val(_child(root, 'DTDocumentID'))
                           or _value(root, 'GTDDocumentID', 'DocumentID'))
                decl = (_find_declaration(dt_link, gtd.get('gtd_number'), ref_id)
                        or last_declaration)
                if decl is None:
                    report.errors.append(
                        f"{name}: не найдена декларация для документа {kind} "
                        f"(DocumentID={doc_id or '?'}, ГТД={gtd.get('gtd_number') or '?'})"
                    )
                    continue
                _store_customs_doc(decl, kind, doc_id,
                                   root.get('DocumentModeID'), xml_bytes, name, report)
                if gtd.get('gtd_number') and not decl.gtd_number:
                    decl.gtd_number = gtd['gtd_number']
                    decl.gtd_date = gtd.get('gtd_date')
                    decl.customs_code = gtd.get('customs_code') or ''
                    decl.save(update_fields=['gtd_number', 'gtd_date', 'customs_code'])
        except Exception as exc:
            report.errors.append(f"{name}: ошибка импорта {kind}: {type(exc).__name__}: {exc}")

    return report
