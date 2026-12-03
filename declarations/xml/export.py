"""
Экспорт Declaration → XML ESADout_CU 5.28.0.
"""
from __future__ import annotations

from decimal import Decimal
from datetime import date
from typing import Any

from lxml import etree

from .ns import NS, DOC_MODE_ID, q
from .mapping.esad import HEADER_MAP, GOODS_MAP, PAYMENT_MAP
from .schema import validate


# ─────────────────────────────────────────────────────────────
# Форматирование значений
# ─────────────────────────────────────────────────────────────

def _fmt(value: Any, vtype: str) -> str | None:
    """Приводит значение модели к строке для XML. None — если пусто."""
    if value is None or value == "":
        return None
    if vtype == "decimal":
        # Decimal → "1234.56", не через float!
        if isinstance(value, Decimal):
            return f"{value:.2f}"
        return f"{Decimal(str(value)):.2f}"
    if vtype == "int":
        return str(int(value))
    if vtype == "date":
        if isinstance(value, date):
            return value.isoformat()
        return str(value)
    if vtype == "bool_str":
        return "1" if value else "0"
    if vtype == "code":
        return str(value).strip() or None
    # str
    return str(value).strip() or None


def _set(parent: etree._Element, tag_ns: str, tag_name: str, value: str) -> etree._Element:
    """Создаёт элемент с namespace и текстом, добавляет к parent."""
    el = etree.SubElement(parent, f"{{{tag_ns}}}{tag_name}")
    el.text = value
    return el


def _ensure_path(parent: etree._Element, path: str, ns_prefix: str = "esad") -> etree._Element:
    """
    Идёт по пути (через точки), создавая промежуточные элементы.
    Возвращает конечный parent, куда писать значение.
    Путь: "A.B.C" → parent имеет A → A.B, возвращает B.
    """
    parts = path.split(".")
    cur = parent
    ns = NS[ns_prefix]
    for part in parts[:-1]:
        # ищем существующий дочерний элемент
        existing = cur.find(f"{{{ns}}}{part}")
        if existing is None:
            existing = etree.SubElement(cur, f"{{{ns}}}{part}")
        cur = existing
    return cur, parts[-1]


# ─────────────────────────────────────────────────────────────
# Предпроверка обязательных полей
# ─────────────────────────────────────────────────────────────

REQUIRED_HEADER = ["1a", "1b", "14", "22a", "22b", "23"]   # минимум для ДТ
REQUIRED_GOODS  = ["31", "32", "33", "35", "38"]            # минимум для товара


def pre_export_check(decl) -> list[str]:
    """Возвращает список ошибок. Пусто — можно экспортировать."""
    errors = []
    for code in REQUIRED_HEADER:
        field = HEADER_MAP[code][1]
        val = getattr(decl, field, None)
        if val in (None, "", 0):
            errors.append(f"Графа {code}: поле «{field}» не заполнено")
    if not decl.items.exists():
        errors.append("Нет ни одного товара в декларации")
    for i, item in enumerate(decl.items.all(), 1):
        for code in REQUIRED_GOODS:
            field = GOODS_MAP[code][1]
            val = getattr(item, field, None)
            if val in (None, "", 0):
                errors.append(f"Товар #{i}, графа {code}: «{field}» не заполнено")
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

    ns = NS["esad"]
    root = etree.Element(
        q("esad", "ESADout_CU"),
        nsmap={k: v for k, v in NS.items() if k in ("esad", "cat_ru", "clt_ru",
                                                    "catESAD", "cltESAD", "RUScat",
                                                    "RUSclt", "RUDECL")},
    )
    root.set("DocumentModeID", DOC_MODE_ID["dt"])

    # ── EECEDocHeaderAddInfo (обязательный по XSD, пустой) ──
    eec = etree.SubElement(root, q("RUScat", "EECEDocHeaderAddInfo"))

    # ── Шапка ДТ ──
    for code, (path, field, vtype) in HEADER_MAP.items():
        raw = getattr(decl, field, None)
        val = _fmt(raw, vtype)
        if val is None:
            continue
        parent, last = _ensure_path(root, path)
        _set(parent, ns, last, val)

    # ── Товарная часть ──
    shipment = etree.SubElement(root, q("esad", "ESADout_CUGoodsShipment"))
    for item in decl.items.all().order_by("item_number"):
        goods = etree.SubElement(shipment, q("esad", "ESADout_CUGoods"))
        for code, (path, field, vtype) in GOODS_MAP.items():
            raw = getattr(item, field, None)
            if vtype == "currency_value":
                # CurrencyValueType: CurrencyQuantity + CurrencyCode
                if raw in (None, "", 0):
                    continue
                cv = etree.SubElement(goods, q("esad", path))
                _set(cv, ns, "CurrencyQuantity", _fmt(raw, "decimal"))
                # Валюта — из шапки (invoice_currency), если поле не задано
                cur = getattr(item, "currency", None) or getattr(decl, "invoice_currency", None)
                if cur:
                    _set(cv, ns, "CurrencyCode", str(cur))
                continue
            val = _fmt(raw, vtype)
            if val is None:
                continue
            parent, last = _ensure_path(goods, path)
            _set(parent, ns, last, val)

    # ── Финальная валидация ──
    xml_bytes = etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)
    ok, errs = validate(xml_bytes, "ESADout_CU.xsd")
    if not ok:
        raise RuntimeError("XSD-валидация не прошла:\n" + "\n".join(errs))
    return xml_bytes