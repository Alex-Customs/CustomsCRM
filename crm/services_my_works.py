"""Поиск, фильтры и экспорт в Excel для раздела «Мои работы»."""
import calendar
import posixpath
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from urllib.parse import urlencode

from django.db.models import Exists, OuterRef, Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from declarations.models import Declaration
from .models import Deal, Document

PERIOD_CHOICES = (
    ('', 'Все периоды'),
    ('current_month', 'Текущий месяц'),
    ('previous_month', 'Прошлый месяц'),
    ('current_year', 'Текущий год'),
    ('custom', 'Заданный период'),
)
PERIOD_LABELS = dict(PERIOD_CHOICES)


def _parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except (ValueError, TypeError):
        return None


def _parse_decimal(value):
    if not value:
        return None
    try:
        return Decimal(str(value).strip().replace(',', '.'))
    except (ValueError, InvalidOperation):
        return None


def resolve_period(params, today=None):
    """Возвращает (date_from, date_to, period_key, under_label)."""
    today = today or timezone.localdate()
    period = (params.get('period') or '').strip()
    date_from = _parse_date(params.get('date_from'))
    date_to = _parse_date(params.get('date_to'))

    if period == 'custom' or (not period and (date_from or date_to)):
        period = 'custom'
    elif period == 'current_month':
        date_from = today.replace(day=1)
        date_to = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    elif period == 'previous_month':
        last_prev_day = today.replace(day=1) - timedelta(days=1)
        date_from = last_prev_day.replace(day=1)
        date_to = last_prev_day
    elif period == 'current_year':
        date_from = date(today.year, 1, 1)
        date_to = date(today.year, 12, 31)
    elif period not in PERIOD_LABELS:
        period = ''

    if date_from and date_to and date_from > date_to:
        date_from, date_to = date_to, date_from

    if period == 'custom':
        if date_from and date_to:
            label = f'с {date_from.strftime("%d.%m.%Y")} по {date_to.strftime("%d.%m.%Y")}'
        elif date_from:
            label = f'с {date_from.strftime("%d.%m.%Y")}'
        elif date_to:
            label = f'по {date_to.strftime("%d.%m.%Y")}'
        else:
            label = 'заданный период не указан'
    elif date_from and date_to:
        label = f'{PERIOD_LABELS[period]} ({date_from.strftime("%d.%m.%Y")} — {date_to.strftime("%d.%m.%Y")})'
    else:
        label = PERIOD_LABELS.get(period, 'Все периоды')

    return date_from, date_to, period, label


def _search_q(token):
    """Условие поиска по всем параметрам работы для одного слова/токена."""
    return (
        # Индекс и реквизиты сделки
        Q(index__icontains=token)
        | Q(title__icontains=token)
        | Q(notes__icontains=token)
        | Q(closing_reason__icontains=token)
        | Q(stage__icontains=token)
        | Q(stage_ref__name__icontains=token)
        | Q(dt_number__icontains=token)
        | Q(invoice_number__icontains=token)
        | Q(contract_number__icontains=token)
        # Клиент
        | Q(company__name__icontains=token)
        | Q(company__short_name__icontains=token)
        | Q(company__inn__icontains=token)
        # Брокер
        | Q(broker__name__icontains=token)
        | Q(broker__short_name__icontains=token)
        # Декларации (Exists, чтобы не умножать строки и не искажать итоги)
        | Exists(Declaration.objects.filter(
            Q(deal_id=OuterRef('pk'))
            & (
                Q(index__icontains=token)
                | Q(gtd_number__icontains=token)
                | Q(declaration_type__icontains=token)
                | Q(reference_number__icontains=token)
                | Q(source_document_id__icontains=token)
                | Q(declarant_info__icontains=token)
            )
        ))
        # Документы к сделке
        | Exists(Document.objects.filter(
            Q(deal_id=OuterRef('pk'))
            & (
                Q(file__icontains=token)
                | Q(doc_type__icontains=token)
                | Q(recognized_text__icontains=token)
            )
        ))
    )


def build_my_works_queryset(user, params, today=None):
    """Сделки пользователя с поиском, фильтрами по полям и периодом."""
    qs = Deal.objects.filter(responsible=user).select_related(
        'company', 'stage_ref', 'broker'
    ).prefetch_related('declarations', 'documents').order_by('-created_at', '-id')

    query = (params.get('q') or '').strip()
    if query:
        # Каждое слово должно где-то совпасть (AND по словам, OR по полям)
        for token in query.split()[:6]:
            qs = qs.filter(_search_q(token))

    choice_filters = {
        'work_type': 'work_type',
        'stage': 'stage',
        'stage_ref': 'stage_ref_id',
        'closing_status': 'closing_status',
        'result_code': 'result_code',
        'payment_type': 'payment_type',
        'checklist_type': 'checklist_type',
        'company_id': 'company_id',
        'broker_id': 'broker_id',
    }
    for param, field in choice_filters.items():
        value = (params.get(param) or '').strip()
        if not value:
            continue
        if field.endswith('_id'):
            if value.isdigit():
                qs = qs.filter(**{field: int(value)})
        else:
            qs = qs.filter(**{field: value})

    for flag in ('is_paid', 'salary_accrued'):
        value = (params.get(flag) or '').strip()
        if value in ('1', '0'):
            qs = qs.filter(**{flag: value == '1'})

    amount_from = _parse_decimal(params.get('amount_from'))
    if amount_from is not None:
        qs = qs.filter(amount__gte=amount_from)
    amount_to = _parse_decimal(params.get('amount_to'))
    if amount_to is not None:
        qs = qs.filter(amount__lte=amount_to)

    date_from, date_to, _period, _label = resolve_period(params, today=today)
    if date_from:
        qs = qs.filter(created_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(created_at__date__lte=date_to)

    return qs


def work_document_summary(deal):
    """Строка «декларация или документ» для карточки сделки и выгрузки."""
    parts = []
    for decl in deal.declarations.all():
        label = (decl.index or '').strip()
        gtd = (decl.gtd_number or '').strip()
        if gtd and gtd not in label:
            label = f'{label} ({gtd})' if label else gtd
        if label:
            parts.append(label)

    for doc in deal.documents.all():
        filename = posixpath.basename((doc.file.name or '').replace('\\', '/'))
        label = ' / '.join(x for x in ((doc.doc_type or '').strip(), filename) if x)
        if label:
            parts.append(label)

    if not parts and (deal.dt_number or '').strip():
        parts.append(f'ДТ {deal.dt_number.strip()}')

    return '; '.join(dict.fromkeys(parts)) or '—'


def build_works_export_url(params):
    """Ссылка на выгрузку с сохранением всех выбранных фильтров и периода."""
    pairs = [
        (k, value)
        for k, values in params.lists()
        if k not in ('export', 'page')
        for value in values
    ]
    pairs.append(('tab', 'works'))
    pairs.append(('export', 'excel'))
    return '?' + urlencode(pairs)


def export_my_works_excel(deals, period_key=''):
    """Формирует .xlsx: индекс, декларация или документ, клиент, стоимость."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Мои работы'
    headers = ['Индекс', 'Декларация или документ', 'Клиент', 'Стоимость']
    ws.append(headers)

    header_fill = PatternFill('solid', fgColor='2F5597')
    for cell in ws[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = header_fill
        cell.alignment = Alignment(vertical='center', wrap_text=True)

    for deal in deals:
        ws.append([
            deal.index or '',
            work_document_summary(deal),
            deal.company.name if deal.company else '',
            float(deal.amount or 0),
        ])
        ws.cell(row=ws.max_row, column=4).number_format = '#,##0.00'
        ws.cell(row=ws.max_row, column=2).alignment = Alignment(wrap_text=True, vertical='top')

    widths = [24, 65, 40, 18]
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = 'A2'
    if ws.max_row > 1:
        ws.auto_filter.ref = f'A1:D{ws.max_row}'

    buf = BytesIO()
    wb.save(buf)
    response = HttpResponse(
        buf.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    safe_period = (period_key or 'all').replace('/', '_')
    response['Content-Disposition'] = f'attachment; filename="my_works_{safe_period}.xlsx"'
    return response
