from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from typing import Any

from declarations.models import CurrencyRate
from references.models import TNVED

ZERO = Decimal('0')
Q2 = Decimal('0.01')


def D(value: Any, default: str = '0') -> Decimal:
    if value in (None, ''):
        return Decimal(default)
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).replace('\xa0', ' ').replace(' ', '').replace(',', '.'))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(default)


def money(value: Decimal) -> Decimal:
    return value.quantize(Q2, rounding=ROUND_HALF_UP)


IMPORT_CUSTOMS_FEES = [
    (Decimal('200000'), Decimal('1067')),
    (Decimal('450000'), Decimal('2134')),
    (Decimal('1200000'), Decimal('4269')),
    (Decimal('2700000'), Decimal('11746')),
    (Decimal('4200000'), Decimal('16524')),
    (Decimal('5500000'), Decimal('21344')),
    (Decimal('7000000'), Decimal('27540')),
    (None, Decimal('30000')),
]
EXPORT_CUSTOMS_FEES = [
    (Decimal('200000'), Decimal('1067')),
    (Decimal('450000'), Decimal('2134')),
    (Decimal('1200000'), Decimal('4269')),
    (Decimal('2700000'), Decimal('11746')),
    (Decimal('4200000'), Decimal('16524')),
    (Decimal('5500000'), Decimal('21344')),
    (Decimal('7000000'), Decimal('27540')),
    (None, Decimal('30000')),
]

INCOTERMS = ['EXW','FCA','FAS','FOB','CFR','CIF','CPT','CIP','DAP','DPU','DDP']
CURRENCIES = ['USD','EUR','CNY','RUB','JPY','KRW','GBP','TRY','KZT']


def customs_fee_for_value(customs_value_rub: Decimal, direction: str = 'import') -> Decimal:
    table = EXPORT_CUSTOMS_FEES if direction == 'export' else IMPORT_CUSTOMS_FEES
    value = D(customs_value_rub)
    for limit, fee in table:
        if limit is None or value <= limit:
            return fee
    return table[-1][1]


def normalize_tnved(code: str) -> str:
    return ''.join(ch for ch in str(code or '') if ch.isdigit())


def get_tnved(code: str):
    digits = normalize_tnved(code)
    if not digits:
        return None
    return TNVED.objects.filter(code=digits, is_active=True).first()


def suggest_tnved(query: str, limit: int = 10) -> list[dict[str, Any]]:
    digits = normalize_tnved(query)
    q = (query or '').strip()
    qs = TNVED.objects.filter(is_active=True)
    if digits:
        qs = qs.filter(code__startswith=digits)
    elif q:
        qs = qs.filter(description__icontains=q)
    else:
        return []
    rows = []
    for obj in qs.order_by('code')[:limit]:
        rows.append({
            'code': obj.code,
            'description': obj.description or '',
            'duty_rate': '' if obj.duty_rate is None else str(obj.duty_rate),
            'duty_rate_text': obj.duty_rate_text or '',
            'vat_rate': '' if obj.vat_rate is None else str(obj.vat_rate),
            'requires_chz': bool(getattr(obj, 'requires_chz', False)),
            'permit_doc': (getattr(obj, 'permit_doc', '') or ''),
        })
    return rows


def get_currency_rate(code: str, on_date=None) -> Decimal | None:
    code = (code or '').strip().upper()
    if not code or code == 'RUB':
        return Decimal('1')
    row = CurrencyRate.get_rate(code, on_date)
    if row:
        return D(row.rate)
    return None


def _parse_duty_text(text: str) -> dict[str, Any]:
    import re
    raw = (text or '').strip().lower().replace(',', '.')
    res = {'percent': None, 'specific_eur': None, 'min_percent': None}
    if not raw:
        return res
    m = re.search(r'(\d+(?:\.\d+)?)\s*%\s*.*?\u043d\u0435\s*\u043c\u0435\u043d\u0435\u0435\s*(\d+(?:\.\d+)?)\s*(\u0435\u0432\u0440\u043e|eur)', raw)
    if m:
        res['percent'] = D(m.group(1)); res['min_percent'] = D(m.group(1)); res['specific_eur'] = D(m.group(2)); return res
    m = re.search(r'(\d+(?:\.\d+)?)\s*(\u0435\u0432\u0440\u043e|eur)\s*(?:\u0437\u0430|/)\s*(?:1\s*)?(\u043a\u0433|\u0448\u0442|\u043f\u0430\u0440\u0443|\u043f\u0430\u0440|\u043b|\u043c3|\u043c2)', raw)
    if m:
        res['specific_eur'] = D(m.group(1)); return res
    m = re.search(r'(\d+(?:\.\d+)?)\s*%', raw)
    if m:
        res['percent'] = D(m.group(1))
    return res


def compute(payload: dict[str, Any]) -> dict[str, Any]:
    direction = (payload.get('direction') or 'import').strip().lower()
    if direction not in ('import', 'export'):
        direction = 'import'
    currency = (payload.get('currency') or 'USD').strip().upper() or 'USD'
    calc_date = payload.get('calc_date') or None
    rate = D(payload.get('currency_rate'))
    if rate <= 0:
        rate = get_currency_rate(currency, calc_date) or Decimal('1')

    lines = payload.get('items') or []
    if not isinstance(lines, list):
        lines = []

    delivery_to_border = D(payload.get('delivery_to_border'))
    delivery_after_border = D(payload.get('delivery_after_border'))
    delivery_currency = (payload.get('delivery_currency') or currency).strip().upper() or currency
    delivery_rate = rate if delivery_currency == currency else (get_currency_rate(delivery_currency, calc_date) or rate)
    delivery_to_border_rub = delivery_to_border * delivery_rate

    insurance_paid = bool(payload.get('insurance_paid'))
    insurance_amount = D(payload.get('insurance_amount')) if insurance_paid else ZERO
    insurance_currency = (payload.get('insurance_currency') or currency).strip().upper() or currency
    insurance_rate = rate if insurance_currency == currency else (get_currency_rate(insurance_currency, calc_date) or rate)
    insurance_rub = insurance_amount * insurance_rate

    is_paid = bool(payload.get('is_paid'))
    paid_currency = (payload.get('paid_currency') or 'RUB').strip().upper() or 'RUB'
    paid_rate = get_currency_rate(paid_currency, calc_date) or (Decimal('1') if paid_currency == 'RUB' else rate)
    # Если товар оплачен и валюта оплаты отличается (особенно RUB), используем курс оплаты для таможенной стоимости.
    goods_rate = rate
    if is_paid and paid_currency:
        if paid_currency == 'RUB':
            # Цена в валюте инвойса, но оплата в рублях: таможенная стоимость учитывает курс оплаты/факта (берем курс ЦБ на дату расчета как курс оплаты).
            goods_rate = rate
        elif paid_currency == currency:
            goods_rate = rate
        else:
            # Оплата в другой валюте: пересчитываем через курс валюты оплаты.
            goods_rate = paid_rate if paid_rate and paid_rate > 0 else rate

    parsed = []
    total_value_rub = ZERO
    total_gross = ZERO
    for raw in lines:
        if not isinstance(raw, dict):
            continue
        qty = D(raw.get('qty'))
        price = D(raw.get('price'))
        value = D(raw.get('value'))
        if value <= 0 and qty > 0 and price > 0:
            value = qty * price
        elif value <= 0 and price > 0:
            value = price
        gross = D(raw.get('gross_weight'))
        net = D(raw.get('net_weight'))
        value_rub = value * goods_rate
        total_value_rub += value_rub
        total_gross += gross
        parsed.append({'raw': raw, 'qty': qty, 'price': price, 'value': value, 'value_rub': value_rub, 'gross': gross, 'net': net})

    computed = []
    duty_total = ZERO
    vat_total = ZERO
    customs_value_total = ZERO
    goods_value_total = ZERO
    for row in parsed:
        raw = row['raw']
        gross = row['gross']
        net = row['net']
        value = row['value']
        value_rub = row['value_rub']
        weight_share = (gross / total_gross) if total_gross > 0 else ZERO
        value_share = (value_rub / total_value_rub) if total_value_rub > 0 else ZERO
        allocated_delivery = delivery_to_border_rub * weight_share
        allocated_insurance = insurance_rub * value_share
        customs_value_rub = value_rub + allocated_delivery + allocated_insurance

        tnved_code = normalize_tnved(raw.get('tnved_code') or '')
        tnved = get_tnved(tnved_code)
        manual_duty = raw.get('duty_rate')
        manual_vat = raw.get('vat_rate')
        duty_rate_percent = D(manual_duty) if manual_duty not in (None, '', False) else None
        vat_rate_percent = D(manual_vat) if manual_vat not in (None, '', False) else None
        duty_text = ''
        permit_doc = (raw.get('permit_doc') or '').strip()
        requires_chz = False
        note = ''
        requires_extra_unit = False
        if tnved:
            duty_text = tnved.duty_rate_text or ('' if tnved.duty_rate is None else f'{tnved.duty_rate}%')
            if duty_rate_percent is None and tnved.duty_rate is not None:
                duty_rate_percent = D(tnved.duty_rate)
            if vat_rate_percent is None and tnved.vat_rate is not None:
                vat_rate_percent = D(tnved.vat_rate)
            if not permit_doc:
                permit_doc = (getattr(tnved, 'permit_doc', '') or '').strip()
            requires_chz = bool(getattr(tnved, 'requires_chz', False))
        parsed_text = _parse_duty_text(duty_text)

        duty_rub = ZERO
        if direction == 'export':
            percent = duty_rate_percent if duty_rate_percent is not None else (parsed_text.get('percent') or ZERO)
            if D(percent) > 0:
                duty_rate_percent = D(percent)
                duty_rub = customs_value_rub * (duty_rate_percent / Decimal('100'))
                note = 'Экспорт: пошлина рассчитана по указанной ставке.'
            else:
                duty_rate_percent = duty_rate_percent if duty_rate_percent is not None else ZERO
                duty_rub = ZERO
                note = 'Экспорт: пошлина по умолчанию 0 (проверьте по товару/ТН ВЭД).'
        else:
            if parsed_text.get('percent') is not None and parsed_text.get('specific_eur') is not None:
                eur_rate = get_currency_rate('EUR', calc_date) or Decimal('0')
                base = gross if gross > 0 else net
                if base <= 0:
                    requires_extra_unit = True
                    note = 'Нужна доп. единица/вес для специфической ставки.'
                ad = customs_value_rub * (parsed_text['percent'] / Decimal('100'))
                specific = base * parsed_text['specific_eur'] * eur_rate
                duty_rub = max(ad, specific)
                duty_rate_percent = parsed_text['percent']
                note = f"Комбинированная ставка: {parsed_text['percent']}%, но не менее {parsed_text['specific_eur']} EUR за кг."
            elif parsed_text.get('specific_eur') is not None:
                eur_rate = get_currency_rate('EUR', calc_date) or Decimal('0')
                base = gross if gross > 0 else net
                if base <= 0:
                    requires_extra_unit = True
                    note = 'Нужна доп. единица/вес для специфической ставки.'
                duty_rub = base * parsed_text['specific_eur'] * eur_rate
                duty_rate_percent = duty_rate_percent if duty_rate_percent is not None else ZERO
                note = f"Специфическая ставка: {parsed_text['specific_eur']} EUR за единицу."
            else:
                percent = duty_rate_percent if duty_rate_percent is not None else (parsed_text.get('percent') or ZERO)
                duty_rate_percent = D(percent)
                duty_rub = customs_value_rub * (duty_rate_percent / Decimal('100'))

        if vat_rate_percent is None:
            vat_rate_percent = Decimal('20')
        vat_rate_percent = D(vat_rate_percent)
        vat_base = customs_value_rub + duty_rub
        vat_rub = vat_base * (vat_rate_percent / Decimal('100'))

        brand = (raw.get('brand') or '').strip()
        brand_hit = None
        if brand:
            try:
                from references.models import BrandRegistry
                brand_hit = BrandRegistry.objects.filter(name__iexact=brand).first()
            except Exception:
                brand_hit = None

        computed.append({
            'product': (raw.get('product') or '').strip(),
            'qty': str(row['qty']),
            'unit': (raw.get('unit') or '').strip(),
            'price': str(row['price']),
            'value': str(money(value)),
            'origin_country': (raw.get('origin_country') or '').strip(),
            'brand': brand,
            'net_weight': str(net),
            'gross_weight': str(gross),
            'tnved_code': tnved_code,
            'tnved_description': (tnved.description if tnved else (raw.get('tnved_description') or '')).strip(),
            'duty_rate': str(duty_rate_percent),
            'duty_rate_text': duty_text,
            'vat_rate': str(vat_rate_percent),
            'permit_doc': permit_doc,
            'permit_note': (raw.get('permit_note') or '').strip(),
            'brand_trois': bool(getattr(brand_hit, 'is_trois', False)),
            'brand_note': getattr(brand_hit, 'note', '') if brand_hit else '',
            'requires_chz': requires_chz,
            'duty_rub': str(money(duty_rub)),
            'vat_rub': str(money(vat_rub)),
            'customs_value_rub': str(money(customs_value_rub)),
            'allocated_delivery_rub': str(money(allocated_delivery)),
            'allocated_insurance_rub': str(money(allocated_insurance)),
            'value_rub': str(money(value_rub)),
            'requires_extra_unit': requires_extra_unit,
            'duty_note': note,
        })
        duty_total += duty_rub
        vat_total += vat_rub
        customs_value_total += customs_value_rub
        goods_value_total += value_rub

    fee = customs_fee_for_value(customs_value_total, direction=direction)
    other_total = D(payload.get('other_payments_total'))
    total = duty_total + vat_total + fee + other_total
    return {
        'direction': direction,
        'currency': currency,
        'currency_rate': str(rate),
        'calc_date': str(calc_date or ''),
        'incoterms': (payload.get('incoterms') or '').upper(),
        'delivery_total': str(money(delivery_to_border + delivery_after_border)),
        'delivery_to_border': str(money(delivery_to_border)),
        'delivery_after_border': str(money(delivery_after_border)),
        'delivery_currency': delivery_currency,
        'is_paid': is_paid,
        'paid_currency': paid_currency,
        'paid_rate': str(paid_rate),
        'insurance_paid': insurance_paid,
        'insurance_amount': str(money(insurance_amount)),
        'insurance_currency': insurance_currency,
        'items': computed,
        'totals': {
            'goods_value_rub': str(money(goods_value_total)),
            'customs_value_rub': str(money(customs_value_total)),
            'duty_rub': str(money(duty_total)),
            'vat_rub': str(money(vat_total)),
            'fee_rub': str(money(fee)),
            'other_rub': str(money(other_total)),
            'total_rub': str(money(total)),
            'items_count': len(computed),
        },
        'warnings': [x['duty_note'] for x in computed if x.get('duty_note')],
    }
