"""
Экспорт Declaration → XML ESADout_CU 5.28.0.

Структура построена по реальному выпущенному ДТ (ESADout_CU, DocumentModeID=1006107E)
и проверяется встроенной XSD-валидацией перед возвратом результата.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from lxml import etree

from .ns import NS, DOC_MODE_ID, q
from .schema import validate

NSMAP = {
    "esad": NS["esad"],
    "cat_ru": NS["cat_ru"],
    "clt_ru": NS["clt_ru"],
    "catESAD": NS["catESAD"],
    "RUScat": NS["RUScat"],
    "RUDECL": NS["RUDECL"],
}

COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
CUSTOMS_OFFICE_RE = re.compile(r"^\d{8}$")
TNVED_RE = re.compile(r"^(\d{4}|\d{6}|\d{8}|\d{10})$")
DOC_CODE_RE = re.compile(r"^\d{5}$")

DOC_CODE_BY_NAME = {
    "cmr": "02015",
    "контракт": "03011",
    "contract": "03011",
    "инвойс": "04021",
    "invoice": "04021",
    "упаковочный лист": "04131",
    "packing list": "04131",
    "отгрузочный (упаковочный) лист": "04131",
    "выписка из егрюл": "04011",
}


# ─────────────────────────────────────────────────────────────
# Форматирование значений
# ─────────────────────────────────────────────────────────────

def _num(value: Any, places: int = 2) -> str | None:
    if value in (None, ""):
        return None
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    quantum = Decimal(1).scaleb(-places)
    text = f"{dec.quantize(quantum):.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _int(value: Any) -> str | None:
    try:
        return str(int(value))
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _split_declaration_type(decl) -> tuple[str, str, str]:
    """Графа 1 хранится как «ЭК 10 ЭД» — раскладываем на три подараздела."""
    tokens = (_text(decl.declaration_type) or "").split()
    procedure = tokens[0] if tokens else ""
    mode = _text(getattr(decl, "customs_mode_code", None)) or (tokens[1] if len(tokens) > 1 else "")
    sign = _text(getattr(decl, "electronic_sign", None)) or (tokens[2] if len(tokens) > 2 else "")
    return procedure, mode, sign


def _doc_code(doc) -> str | None:
    code = _text(doc.doc_code)
    if code and DOC_CODE_RE.fullmatch(code):
        return code
    name = (_text(doc.name) or "").lower().strip()
    return DOC_CODE_BY_NAME.get(name)


def _organization_name(company) -> str | None:
    if not company:
        return None
    return _text(company.short_name) or _text(company.name)


# ─────────────────────────────────────────────────────────────
# Построение XML
# ─────────────────────────────────────────────────────────────

def _add(parent: etree._Element, prefix: str, tag: str, value: Any,
         formatter=None) -> etree._Element | None:
    if formatter is not None:
        value = formatter(value)
    else:
        value = _text(value)
    if value is None:
        return None
    el = etree.SubElement(parent, q(prefix, tag))
    el.text = str(value)
    return el


def _append_party(shipment: etree._Element, tag: str, company,
                  declarant_company, fallback: str | None):
    """Гр. 2 / 8: либо EqualIndicator, либо наименование организации."""
    party = etree.SubElement(shipment, q("esad", tag))
    if company is None or company.pk == getattr(declarant_company, "pk", None):
        _add(party, "RUDECL", "EqualIndicator", "1")
        return
    _add(party, "cat_ru", "OrganizationName", _organization_name(company) or fallback)


def _append_declarant(shipment: etree._Element, decl):
    declarant = etree.SubElement(shipment, q("esad", "ESADout_CUDeclarant"))
    company = decl.declarant_company
    name = _organization_name(company) or _text(decl.declarant_info)
    if not name and getattr(decl, "declarant", None):
        name = decl.declarant.get_full_name() or decl.declarant.username
    if name:
        _add(declarant, "cat_ru", "OrganizationName", name)
        _add(declarant, "cat_ru", "OrganizationLanguage", "RU")
        if company:
            features = etree.SubElement(declarant, q("cat_ru", "RFOrganizationFeatures"))
            _add(features, "cat_ru", "OGRN", company.ogrn)
            _add(features, "cat_ru", "INN", company.inn)
            _add(features, "cat_ru", "KPP", company.kpp)
    else:
        # Декларант совпадает с заполнителем — допустимый минимальный вариант
        _add(declarant, "RUDECL", "EqualIndicator", "1")


def _append_documents(goods: etree._Element, item, documents):
    for doc in documents:
        if doc.related_item_id not in (None, item.pk):
            continue
        code = _doc_code(doc)
        if not code:
            continue
        el = etree.SubElement(goods, q("esad", "ESADout_CUPresentedDocument"))
        _add(el, "cat_ru", "PrDocumentName", doc.name)
        _add(el, "cat_ru", "PrDocumentNumber", doc.number)
        _add(el, "cat_ru", "PrDocumentDate", doc.date, lambda v: v.isoformat()
             if isinstance(v, date) else _text(v))
        _add(el, "catESAD", "PresentedDocumentModeCode", code)


# ─────────────────────────────────────────────────────────────
# Предпроверка
# ─────────────────────────────────────────────────────────────

def pre_export_check(decl) -> list[str]:
    """Возвращает список ошибок. Пустой список — можно экспортировать."""
    errors: list[str] = []
    procedure, mode, sign = _split_declaration_type(decl)

    if not re.fullmatch(r"[А-ЯA-Z]{2}", procedure or ""):
        errors.append("Графа 1: укажите «ИМ» или «ЭК» в поле «Тип декларации»")
    if not re.fullmatch(r"\d{2}", mode or ""):
        errors.append("Графа 1: код таможенной процедуры должен содержать 2 цифры")
    if not sign:
        errors.append("Графа 1: укажите признак электронной ДТ (например, «ЭД»)")

    if not _text(decl.edoc_code):
        errors.append("Не указан код электронного документа (EDocCode)")
    if not decl.total_customs_value or Decimal(str(decl.total_customs_value)) <= 0:
        errors.append("Графа 12: общая таможенная стоимость должна быть больше нуля")
    if not CURRENCY_RE.fullmatch(_text(decl.invoice_currency) or ""):
        errors.append("Графа 22: валюта счёта должна быть трёхбуквенным кодом (USD, EUR, RUB)")
    if not decl.invoice_amount or Decimal(str(decl.invoice_amount)) <= 0:
        errors.append("Графа 22: сумма по счёту должна быть больше нуля")
    if not decl.currency_rate or Decimal(str(decl.currency_rate)) <= 0:
        errors.append("Графа 23: курс валюты должен быть больше нуля")

    items = list(decl.items.all().order_by("item_number"))
    if not items:
        errors.append("Нет ни одного товара в декларации")
    for i, item in enumerate(items, 1):
        if not _text(item.description):
            errors.append(f"Товар #{i}, графа 31: не заполнено описание товара")
        if not TNVED_RE.fullmatch(_text(item.tnved_code) or ""):
            errors.append(f"Товар #{i}, графа 33: код ТН ВЭД должен содержать 4, 6, 8 или 10 цифр")
        for label, value in (("графа 35 — вес брутто", item.gross_weight),
                             ("графа 38 — вес нетто", item.net_weight)):
            if value is None or Decimal(str(value)) <= 0:
                errors.append(f"Товар #{i}, {label}: значение должно быть больше нуля")

    for doc in decl.documents.all():
        if not _doc_code(doc):
            errors.append(
                f"Документ «{doc.name or doc.id}»: неизвестный код графы 44 — "
                "укажите 5 цифр или название из справочника (CMR, контракт, инвойс, упаковочный лист)"
            )
    return errors


# ─────────────────────────────────────────────────────────────
# Экспорт
# ─────────────────────────────────────────────────────────────

def export_declaration(decl) -> bytes:
    """
    Declaration → XML (ESADout_CU).

    Бросает ValueError, если pre_export_check не прошёл.
    Бросает RuntimeError, если XSD-валидация не прошла.
    """
    errors = pre_export_check(decl)
    if errors:
        raise ValueError("Нельзя экспортировать:\n" + "\n".join(errors))

    procedure, mode, sign = _split_declaration_type(decl)
    root = etree.Element(q("esad", "ESADout_CU"), nsmap=NSMAP)
    root.set("DocumentModeID", DOC_MODE_ID["dt"])

    # ── Обязательный DocumentID (BaseDocType) ──
    _add(root, "cat_ru", "DocumentID", decl.document_id or DOC_MODE_ID["dt"])

    # ── Обязательные технологические реквизиты ──
    header = etree.SubElement(root, q("esad", "EECEDocHeaderAddInfo"))
    _add(header, "RUScat", "EDocCode", decl.edoc_code or "R.036")
    _add(header, "RUScat", "EDocDateTime",
         decl.edoc_datetime or datetime.now(),
         lambda v: v.isoformat(timespec="seconds") if isinstance(v, datetime) else _text(v))
    _add(header, "RUScat", "LanguageCode", "RU")
    _add(header, "RUScat", "SourceCountryCode", "RU")
    _add(header, "RUScat", "DestinationCountryCode", "RU")

    # ── Графа 1 ──
    _add(root, "esad", "CustomsProcedure", procedure)
    _add(root, "esad", "CustomsModeCode", mode)
    _add(root, "esad", "ElectronicDocumentSign", sign)

    # ── Товарная партия ──
    shipment = etree.SubElement(root, q("esad", "ESADout_CUGoodsShipment"))
    _add(shipment, "catESAD", "OriginCountryName", decl.country_origin)
    origin_code = _text(decl.country_origin)
    if origin_code and COUNTRY_RE.fullmatch(origin_code):
        _add(shipment, "catESAD", "OriginCountryCode", origin_code)
    _add(shipment, "catESAD", "TotalGoodsNumber", decl.total_goods or decl.items.count(), _int)
    _add(shipment, "catESAD", "TotalPackageNumber", decl.total_places, _int)
    _add(shipment, "catESAD", "TotalSheetNumber", "1")
    _add(shipment, "catESAD", "TotalCustCost", decl.total_customs_value, lambda v: _num(v, 2))
    _add(shipment, "catESAD", "CustCostCurrencyCode", "RUB")

    _append_party(shipment, "ESADout_CUConsignor", decl.sender,
                  decl.declarant_company, _text(decl.sender.name) if decl.sender_id else None)
    _append_party(shipment, "ESADout_CUConsignee", decl.receiver,
                  decl.declarant_company, _text(decl.receiver.name) if decl.receiver_id else None)

    financial = etree.SubElement(shipment, q("esad", "ESADout_CUFinancialAdjustingResponsiblePerson"))
    _add(financial, "esad", "DeclarantEqualFlag", "1")
    _append_declarant(shipment, decl)

    # Гр. 30 — местонахождение товаров
    office = _text(decl.customs_office)
    if CUSTOMS_OFFICE_RE.fullmatch(office or ""):
        location = etree.SubElement(shipment, q("esad", "ESADout_CUGoodsLocation"))
        _add(location, "esad", "InformationTypeCode", "99")
        _add(location, "esad", "CustomsOffice", office)
        _add(location, "esad", "CustomsCountryCode", "RU")

    # Гр. 15, 17, 19
    consignment = etree.SubElement(shipment, q("esad", "ESADout_CUConsigment"))
    _add(consignment, "catESAD", "ContainerIndicator", "1" if _text(decl.containers) else "0")
    dispatch = _text(decl.country_departure)
    if dispatch and COUNTRY_RE.fullmatch(dispatch):
        _add(consignment, "catESAD", "DispatchCountryCode", dispatch)
    destination = _text(decl.country_destination)
    if destination and COUNTRY_RE.fullmatch(destination):
        _add(consignment, "catESAD", "DestinationCountryCode", destination)

    # Гр. 11, 20, 22, 23, 24
    contract = etree.SubElement(shipment, q("esad", "ESADout_CUMainContractTerms"))
    _add(contract, "catESAD", "ContractCurrencyCode", decl.invoice_currency)
    _add(contract, "catESAD", "ContractCurrencyRate", decl.currency_rate, lambda v: _num(v, 4))
    _add(contract, "catESAD", "TotalInvoiceAmount", decl.invoice_amount, lambda v: _num(v, 2))
    trade_country = _text(decl.trade_country)
    if trade_country and COUNTRY_RE.fullmatch(trade_country):
        _add(contract, "catESAD", "TradeCountryCode", trade_country)
    nature = _text(decl.deal_character)
    if nature and re.fullmatch(r"\d{3}", nature):
        _add(contract, "catESAD", "DealNatureCode", nature)
    if _text(decl.delivery_terms):
        terms = etree.SubElement(contract, q("catESAD", "CUESADDeliveryTerms"))
        _add(terms, "cat_ru", "DeliveryPlace", decl.goods_location)
        _add(terms, "cat_ru", "DeliveryTermsStringCode", decl.delivery_terms)

    documents = list(decl.documents.all().order_by("id"))
    for item in decl.items.all().order_by("item_number"):
        goods = etree.SubElement(shipment, q("esad", "ESADout_CUGoods"))
        _add(goods, "catESAD", "GoodsNumeric", item.item_number, _int)
        _add(goods, "catESAD", "GoodsDescription", item.description)
        _add(goods, "catESAD", "GrossWeightQuantity", item.gross_weight, lambda v: _num(v, 3))
        _add(goods, "catESAD", "NetWeightQuantity", item.net_weight, lambda v: _num(v, 3))
        _add(goods, "catESAD", "InvoicedCost", item.price, lambda v: _num(v, 2))
        _add(goods, "catESAD", "InvoicedCurrencyCode", decl.invoice_currency)
        _add(goods, "catESAD", "CustomsCost", item.customs_value, lambda v: _num(v, 2))
        _add(goods, "catESAD", "StatisticalCost", item.stat_value, lambda v: _num(v, 2))
        _add(goods, "catESAD", "GoodsTNVEDCode", item.tnved_code)
        item_origin = _text(item.country_origin) or origin_code
        if item_origin and COUNTRY_RE.fullmatch(item_origin):
            _add(goods, "catESAD", "OriginCountryCode", item_origin)
        _add(goods, "catESAD", "CustomsCostCorrectMethod", item.mos_code)
        if _text(item.preferences):
            # CUPreferenciiType: все четыре поля обязательны (sample: ОО / ОО / - / --)
            preferences = etree.SubElement(goods, q("catESAD", "Preferencii"))
            duty = _text(item.preferences)
            _add(preferences, "catESAD", "CustomsTax", "ОО")
            _add(preferences, "catESAD", "CustomsDuty", duty if len(duty or "") == 2 else "ОО")
            _add(preferences, "catESAD", "Excise", "-")
            _add(preferences, "catESAD", "Rate", "--")
        _add(goods, "esad", "LanguageGoods", "RU")
        _append_documents(goods, item, documents)

    xml_bytes = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", pretty_print=True
    )
    ok, errs = validate(xml_bytes, "ESADout_CU.xsd")
    if not ok:
        raise RuntimeError("XSD-валидация не прошла:\n" + "\n".join(errs))
    return xml_bytes
