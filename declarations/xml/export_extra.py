"""Генерация ДТС (DTSout_CU) и КТС (KTSout_CU) из данных ДТ.

Скелеты проверены на XSD 5.28 через ``declarations.xml.schema.validate``.
Документы создаются как *спутники* уже существующей ДТ: ссылка на неё
передаётся в RefDocumentID / GTDDocumentID (ДТС) и DTDocumentID (КТС).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from lxml import etree

from .ns import NS, DOC_MODE_ID, q
from .schema import validate


DTS_NSMAP = {
    "dts": NS["dts"],
    "cat_ru": NS["cat_ru"],
    "RUScat": NS["RUScat"],
    "RUDECL": NS["RUDECL"],
    "catEDTS": NS["catEDTS"],
    "clt_ru": NS["clt_ru"],
}
KTS_NSMAP = {
    "kts": NS["kts"],
    "cat_ru": NS["cat_ru"],
    "catESAD": NS["catESAD"],
    "catEKTS": NS["catEKTS"],
    "clt_ru": NS["clt_ru"],
}


def _text(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _amount(value) -> str:
    try:
        dec = Decimal(str(value or 0))
    except (InvalidOperation, ValueError, TypeError):
        dec = Decimal(0)
    return f"{dec:.2f}"


def _int(value) -> str:
    try:
        return str(int(value))
    except (TypeError, ValueError):
        return "1"


def _add(parent, prefix: str, tag: str, value, formatter=None):
    value = formatter(value) if formatter else _text(value)
    if value is None:
        return None
    el = etree.SubElement(parent, q(prefix, tag))
    el.text = str(value)
    return el


def _org_name(company) -> str | None:
    if not company:
        return None
    return _text(getattr(company, "short_name", None)) or _text(getattr(company, "name", None))


def _party(parent, prefix: str, company, fallback: str | None):
    name = _org_name(company) or fallback
    if name:
        _add(parent, "cat_ru", "OrganizationName", name)
        if company:
            features = etree.SubElement(parent, q("cat_ru", "RFOrganizationFeatures"))
            _add(features, "cat_ru", "OGRN", company.ogrn)
            _add(features, "cat_ru", "INN", company.inn)
            _add(features, "cat_ru", "KPP", company.kpp)


def _gtd_block(parent, prefix: str, tag: str, decl):
    if not decl.gtd_number:
        return
    block = etree.SubElement(parent, q(prefix, tag))
    # cat_ru:GTDIDType: CustomsCode + RegistrationDate + GTDNumber, все обязательны.
    _add(block, "cat_ru", "CustomsCode", decl.customs_code or "00000000")
    reg_date = (decl.gtd_date.isoformat() if decl.gtd_date
                else (decl.edoc_datetime.date().isoformat()
                      if getattr(decl, "edoc_datetime", None)
                      else date.today().isoformat()))
    _add(block, "cat_ru", "RegistrationDate", reg_date)
    _add(block, "cat_ru", "GTDNumber", decl.gtd_number)


def _validate(xml_bytes: bytes, schema_file: str) -> bytes:
    ok, errs = validate(xml_bytes, schema_file)
    if not ok:
        raise RuntimeError(
            f"{schema_file}: XSD-валидация не прошла:\n" + "\n".join(errs)
        )
    return xml_bytes


def _serialize(root) -> bytes:
    return etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", pretty_print=True
    )


# ─────────────────────────────────────────────────────────────
# ДТС
# ─────────────────────────────────────────────────────────────
def export_dts(decl, form: int = 1) -> bytes:
    """Declaration → DTSout_CU (ДТС-1 при form=1, ДТС-2 при form=2)."""
    root = etree.Element(q("dts", "DTSout_CU"), nsmap=DTS_NSMAP)
    root.set("DocumentModeID", DOC_MODE_ID["dts"])
    _add(root, "cat_ru", "DocumentID", str(uuid.uuid4()))
    _add(root, "cat_ru", "RefDocumentID", decl.document_id or None)

    header = etree.SubElement(root, q("dts", "EECEDocHeaderAddInfo"))
    _add(header, "RUScat", "EDocCode", "R.036")
    _add(header, "RUScat", "EDocDateTime",
         decl.edoc_datetime or datetime.now(),
         lambda v: v.isoformat(timespec="seconds") if isinstance(v, datetime) else _text(v))
    _add(header, "RUScat", "LanguageCode", "RU")
    _add(header, "RUScat", "SourceCountryCode", "RU")
    _add(header, "RUScat", "DestinationCountryCode", "RU")

    _add(root, "dts", "GTDDocumentID", decl.document_id or None)
    _add(root, "dts", "ElectronicDocumentSign", "ЭД")
    _add(root, "dts", "FormDTS", form, _int)
    method = (list(decl.items.all().order_by("item_number")) or [None])[0]
    _add(root, "dts", "CustomsCostMethodCode",
         getattr(method, "mos_code", None) or "1")

    seller = etree.SubElement(root, q("dts", "DTSoutSeller"))
    _party(seller, "dts", decl.sender,
           decl.sender.name if getattr(decl, "sender_id", None) else None)
    buyer = etree.SubElement(root, q("dts", "DTSoutBuyer"))
    _party(buyer, "dts", decl.receiver,
           decl.receiver.name if getattr(decl, "receiver_id", None) else None)

    for doc in decl.documents.all().order_by("id"):
        el = etree.SubElement(root, q("dts", "DTSInvoiceDocuments"))
        _add(el, "cat_ru", "PrDocumentName", doc.name)
        _add(el, "cat_ru", "PrDocumentNumber", doc.number)
        _add(el, "cat_ru", "PrDocumentDate",
             doc.date.isoformat() if isinstance(doc.date, date) else _text(doc.date))
        _add(el, "catEDTS", "PresentedDocumentModeCode", doc.doc_code)

    rate = Decimal(str(decl.currency_rate or 0)) or Decimal(1)
    currency = _text(decl.invoice_currency) or "USD"
    doc_date = decl.edoc_datetime.date().isoformat() if decl.edoc_datetime else date.today().isoformat()
    for item in decl.items.all().order_by("item_number"):
        cost = etree.SubElement(root, q("dts", "DTSout_CUGoodsCustomsCost"))
        _add(cost, "dts", "SheetNumber", "2")
        _add(cost, "dts", "SheetGoodsSerialNumber", item.item_number, _int)
        _add(cost, "dts", "GTDGoodsNumber", item.item_number, _int)
        _add(cost, "dts", "GoodsTNVEDCode", item.tnved_code)
        _add(cost, "dts", "NationalDeclaredCustomsCost", item.customs_value, _amount)
        _add(cost, "dts", "DollarDeclaredCustomsCost",
             Decimal(str(item.customs_value or 0)) / rate if rate else 0, _amount)
        exchange = etree.SubElement(cost, q("dts", "ExchangeRate"))
        _add(exchange, "RUScat", "CurrencyRate", rate)
        _add(exchange, "RUScat", "CurrencyA3Code", currency)
        _add(exchange, "RUScat", "ScaleNumber", "0")
        _add(cost, "dts", "CurrencyDate", doc_date)
        _add(cost, "dts", "MethodNumberCode", item.mos_code or "1")

    _gtd_block(root, "dts", "GTDNumber", decl)
    etree.SubElement(root, q("dts", "DTSout_CUFilledPerson"))
    _add(root, "dts", "LNPFilledPerson", None)

    declarant = etree.SubElement(root, q("dts", "DTSoutDeclarant"))
    _party(declarant, "dts", decl.declarant_company or decl.sender,
           decl.declarant_info or None)

    terms = etree.SubElement(root, q("dts", "DeliveryTerms"))
    _add(terms, "cat_ru", "DeliveryPlace", decl.goods_location or None)
    _add(terms, "cat_ru", "DeliveryTermsStringCode", decl.delivery_terms or None)

    return _validate(_serialize(root), "DTSout_CU.xsd")


# ─────────────────────────────────────────────────────────────
# КТС
# ─────────────────────────────────────────────────────────────
def export_kts(decl, number: int = 1) -> bytes:
    """Declaration → KTSout_CU (КТС)."""
    root = etree.Element(q("kts", "KTSout_CU"), nsmap=KTS_NSMAP)
    root.set("DocumentModeID", DOC_MODE_ID["kts"])
    _add(root, "cat_ru", "DocumentID", str(uuid.uuid4()))
    _add(root, "cat_ru", "RefDocumentID", decl.document_id or None)
    _add(root, "kts", "DTDocumentID", decl.document_id or None)

    _add(root, "kts", "KTSNumber", number, _int)
    _add(root, "kts", "CurrencyCode", "643")
    _add(root, "kts", "Adjustment", "1")
    _add(root, "kts", "ExecutionDate",
         decl.edoc_datetime.date().isoformat() if decl.edoc_datetime else date.today().isoformat())

    shipment = etree.SubElement(root, q("kts", "KTSout_CUGoodsShipment"))
    items = list(decl.items.all().order_by("item_number"))
    _add(shipment, "catEKTS", "TotalGoodsNumber", len(items) or decl.total_goods, _int)
    _add(shipment, "catEKTS", "TotalCustomsAmount", decl.total_customs_value, _amount)
    etree.SubElement(shipment, q("kts", "KTSContractTerms"))

    for item in items:
        goods = etree.SubElement(shipment, q("kts", "KTSoutGoodsItem"))
        _add(goods, "catESAD", "GoodsNumeric", item.item_number, _int)
        _add(goods, "catESAD", "GoodsDescription", item.description)
        _add(goods, "catESAD", "GrossWeightQuantity", item.gross_weight)
        _add(goods, "catESAD", "NetWeightQuantity", item.net_weight)
        _add(goods, "catESAD", "GoodsTNVEDCode", item.tnved_code)
        _add(goods, "catEKTS", "Adjustment1TypeCode", "0")
        _add(goods, "catEKTS", "Adjustment3TypeCode", "0")
        _add(goods, "catEKTS", "PreviousCustomsCost", item.customs_value, _amount)
        adj2 = etree.SubElement(goods, q("catEKTS", "Adjustment2TypeCode"))
        for tag in ("BasisCalculating", "AddAccrual", "Cost", "BasisCompilationKTS"):
            _add(adj2, "catEKTS", tag, "0")

    _gtd_block(root, "kts", "DTNumber", decl)
    etree.SubElement(root, q("kts", "FilledPerson"))
    return _validate(_serialize(root), "KTSout_CU.xsd")


def export_document(decl, kind: str) -> bytes:
    """Диспетчер экспорта для кнопок «ДТ / ДТС / КТС»."""
    if kind == 'dt':
        from .export import export_declaration
        return export_declaration(decl)
    if kind == 'dts':
        return export_dts(decl)
    if kind == 'kts':
        return export_kts(decl)
    raise ValueError(f"Неизвестный вид документа: {kind}")
