import csv, os, datetime, json, random, qrcode, base64, re, traceback, requests, time, imaplib, email, shutil, uuid, tempfile

from docx import Document as DocxDocument
from docx.oxml.ns import qn
from django.conf import settings
from io import BytesIO
from urllib.parse import quote
from email.header import decode_header
import pytesseract
from PIL import Image
from pdf2image import convert_from_path
from django.http import HttpResponse
from decimal import Decimal, InvalidOperation
from email.utils import parseaddr
from dateutil.relativedelta import relativedelta

from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponse
from django.db.models import Count, Exists, Sum, Q, F, ExpressionWrapper, FloatField, DecimalField
from django.db.models.functions import Coalesce
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.contrib import messages as flash_messages

# --- ИМПОРТЫ ИЗ ЯДРА CRM ---
from .models import (
    Deal, Company, Task, CalculationHistory, DealHistory,
    Broker, ContactPerson, PipelineStage, DocumentChecklistItem, StageTaskTemplate,
    Document, BrokerContract, BrokerInvoice, ClosingDocument,
    DeclarationCheckReport, Supplier, DealPurchase, PurchaseDocument,
    Project, ProjectNote, DealLink,
)

# --- ИМПОРТЫ ИЗ CORE ---
from core.models import UserProfile, GlobalSettings, Child, WORK_TYPES
from core.decorators import module_required

# --- ИМПОРТЫ ИЗ ДЕКЛАРАЦИЙ ---
from declarations.models import (
    Declaration, DeclarationItem, DeclarationDocument, DeclarationFieldSettings,
    DeclarationGraphAttachment, DeclarationGraphExplanation,
)

# --- ИМПОРТЫ ИЗ HR ---
from hr.models import Salary, CommissionRule, Position, EmployeePosition, Penalty

# --- ИМПОРТЫ ИЗ QUIZZES ---
from quizzes.models import (
    QuestionBlock, ChecklistQuestion, ChecklistAnswer, 
    AnswerOption, QuizCategory, 
    QuizQuestion, QuizOption, QuizResult,
)

# --- ИМПОРТЫ ИЗ REFERENCES ---
from references.models import ReferenceArticle

# --- ИМПОРТЫ ИЗ MESSAGING ---
from django.core.mail import EmailMessage
from messaging.counters import (
    incoming_messages_qs, message_counts, normalize_quick_filter,
    quick_filter_urls, reply_exists_subquery, unanswered_messages_qs,
)
from messaging.models import Channel, Message

# --- ИМПОРТЫ СЕРВИСОВ ---
from . import services_yandex_disk as ydisk
from . import services_my_works as my_works

# --- ИМПОРТЫ ФОРМ ---
from .forms import (
    TaskForm, TaskEditForm, DocumentForm, ProjectForm, CalculationForm,
    DealForm, DealEditForm, ContactForm, CompanyForm,
    BrokerContractForm, BrokerInvoiceForm, ClosingDocumentForm,
    CloseDealForm, DealLinkForm
)
from core.forms import UserProfileForm, GlobalSettingsForm, ChildForm
from declarations.forms import (
    DeclarationFieldSettingsForm, DeclarationForm, DeclarationItemForm, DeclarationDocumentForm
)
from hr.forms import SalaryForm, PositionForm, EmployeePositionForm, PenaltyForm

from .calculator import CustomsCalculator
from .services import get_company_by_inn
from .documents import generate_contract_docx, generate_contract_pdf, generate_invoice_pdf
from .services_messaging import (
    send_telegram_message, send_email_message, send_wazzup_message,
    resolve_deal_for_message, create_inbound_messages, detect_wazzup_chat_type,
    find_company_contact, get_open_deals_for_contact,
)
from .utils import create_default_checklist, create_tasks_for_stage

def unread_messages_count(request):
    if request.user.is_authenticated:
        return {
            'unassigned_messages_count': Message.objects.filter(
                deal__isnull=True, direction='in', is_rejected=False
            ).count()
        }
    return {}

def analytics_deals(request):
    # 1. Определяем период
    period = request.GET.get('period', 'month')
    today = timezone.now().date()
    start_date = None
    
    if period == 'month':
        start_date = today - timedelta(days=30)
    elif period == 'quarter':
        start_date = today - timedelta(days=90)
    elif period == 'year':
        start_date = today - timedelta(days=365)
    elif period == 'custom':
        date_from = request.GET.get('date_from')
        if date_from:
            start_date = date_from

    # Базовый QuerySet
    deals_qs = Deal.objects.all()
    if start_date:
        deals_qs = deals_qs.filter(created_at__date__gte=start_date)

    # 2. Воронка продаж
    stages_data = (
        deals_qs
        .values('stage_ref__id', 'stage_ref__name', 'stage_ref__color', 'stage_ref__order')
        .annotate(
            deal_count=Count('id'),
            total_amount=Coalesce(
                Sum('amount'), 
                0, 
                output_field=DecimalField(max_digits=12, decimal_places=2)
            ),
        )
        .order_by('stage_ref__order')
    )

    stage_labels, stage_counts, stage_sums, stage_colors = [], [], [], []
    for stage in stages_data:
        stage_labels.append(stage['stage_ref__name'] or 'Без этапа')
        stage_counts.append(stage['deal_count'])
        stage_sums.append(float(stage['total_amount']))
        stage_colors.append(stage['stage_ref__color'] or '#4CAF50')

    chart_data = {
        'labels': stage_labels,
        'counts': stage_counts,
        'sums': stage_sums,
        'colors': stage_colors,
    }

    # 3. Эффективность сотрудников
    employees_data = (
        deals_qs
        .values(
            'responsible__id',
            'responsible__username',
            'responsible__first_name',
            'responsible__last_name',
        )
        .annotate(
            deals_count=Count('id'),
            paid_sum=Coalesce(
                Sum('amount', filter=Q(is_paid=True)),
                0,
                output_field=DecimalField(max_digits=12, decimal_places=2)
            ),
            won_count=Count('id', filter=Q(closing_status='won')),
        )
        .order_by('-paid_sum')
    )
    
    employee_stats = []
    for emp in employees_data:
        full_name = f"{emp['responsible__last_name'] or ''} {emp['responsible__first_name'] or ''}".strip()
        name = full_name or emp['responsible__username'] or 'Неизвестный'

        # 1) Задачи (как было)
        tasks_qs = Task.objects.filter(
            assigned_to_id=emp['responsible__id'],
            is_completed=True,
        )
        if start_date:
            tasks_qs = tasks_qs.filter(created_at__date__gte=start_date)
        tasks_completed = tasks_qs.count()

        # 2) НОВОЕ: сумма закупок по сделкам этого сотрудника за период
        purchases_qs = DealPurchase.objects.filter(
            deal__responsible_id=emp['responsible__id'],
        )
        if start_date:
            purchases_qs = purchases_qs.filter(deal__created_at__date__gte=start_date)
        purchases_total = purchases_qs.aggregate(
            total=Coalesce(
                Sum('amount'),
                0,
                output_field=DecimalField(max_digits=12, decimal_places=2)
            )
        )['total'] or 0

        # 3) НОВОЕ: маржа = оплаченная сумма - закупки
        paid_sum = float(emp['paid_sum'] or 0)
        margin_sum = paid_sum - float(purchases_total)

        employee_stats.append({
            'name': name,
            'deals_count': emp['deals_count'],
            'won_count': emp['won_count'],
            'paid_sum': paid_sum,
            'purchases_sum': float(purchases_total),   # ← новое
            'margin_sum': margin_sum,                    # ← новое
            'tasks_completed': tasks_completed,
        })

    context = {
        'period': period,
        'start_date': start_date,
        'end_date': today,
        'chart_data': json.dumps(chart_data),
        'employee_stats': employee_stats,
    }
    return render(request, 'crm/analytics_deals.html', context)


def can_assign_task(user, target_user):
    """Проверяет, может ли user ставить задачи target_user."""
    if user.is_superuser or user.is_staff:
        return True
    
    # Получаем должности обоих
    from hr.models import EmployeePosition
    user_positions = EmployeePosition.objects.filter(user=user, is_active=True).values_list('position_id', flat=True)
    target_positions = EmployeePosition.objects.filter(user=target_user, is_active=True).values_list('position_id', flat=True)
    
    # Если у target_user есть должность, у которой parent_id входит в должности user
    from hr.models import Position
    return Position.objects.filter(id__in=target_positions, parent_id__in=user_positions).exists()

# --- ИМПОРТ СКЛОНЕНИЯ ФИО ---
import petrovich

MONTH_NAMES = [
    '', 'Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь',
    'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь',
]

MONTH_NAMES_GENITIVE = [
    '', 'января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
    'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'
]

# ... (весь остальной код вьюх остается без изменений, он будет использовать правильные модели)


# ============================================================
#  СПИСОК ВСЕХ ГРАФ ДТ (для настроек раскладки)
# ============================================================
DECLARATION_FIELDS = {
    '1': 'ДЕКЛАРАЦИЯ',
    '2': 'Отправитель/Экспортёр',
    '3': 'Формы',
    '4': 'Отгр. спец.',
    '5': 'Всего тов.',
    '6': 'Всего мест',
    '7': 'Справочный номер',
    '8': 'Получатель',
    '9': 'Лицо, ответств. за фин. урегулирование',
    '11': 'Торг. страна',
    '12': 'Общая таможенная стоимость',
    '14': 'Декларант',
    '15': 'Код и наименование страны отпр./эксп.',
    '16': 'Код и наименование страны происхождения',
    '17': 'Код и наименование страны назначения',
    '18': 'Идентификация и страна рег. тр. средства при отпр./прибытии',
    '19': 'Конт.',
    '20': 'Условия поставки',
    '21': 'Идентификация и страна рег. активного трансл. средства на границе',
    '22': 'Валюта и общая сумма по счету',
    '23': 'Курс валюты',
    '24': 'Характ. сд.',
    '25': 'Вид транспорта на границе',
    '26': 'Вид транспорта внутри страны',
    '29': 'Орган выезда/выезда',
    '30': 'Местонахождение товаров',
    '31': 'Маркировка и кол.-Номера конт.',
    '32': 'Товар',
    '33': 'Код товара',
    '34': 'Код страны происх.',
    '35': 'Вес брутто (кг)',
    '36': 'Преференции',
    '37': 'ПРОЦЕДУРА',
    '38': 'Вес нетто (кг)',
    '39': 'Квота',
    '40': 'Общая декларация/предшествующий документ',
    '41': 'Дополнительная единица измерения',
    '42': 'Цена товара',
    '43': 'Код МОС',
    '44': 'Дополнит. информация / Документы',
    '45': 'Таможенная стоимость',
    '46': 'Стат. стоимость',
    '47': 'Исчисление платежей',
    '48': 'Отсрочка',
    '51': 'Предполагаемые органы транзита',
    '54': 'Место и дата',
    'C': 'Служебные отметки',
    'D': 'Завершение таможенного оформления',
}


# ============================================================
#  РЕЖИМ «СВОЙ»: БЛАНК ДТ (сетка граф по образцу бланка)
# ============================================================
BLANK_EXTRA_LABELS = {
    'A': 'Служебные отметки',
    'B': 'Контроль таможни',
    '47': 'Исчисление платежей',
    '48': 'Отсрочка платежа',
    '51': 'Предполагаемые органы транзита',
}

# Все графы, для которых можно настроить пояснение (общие для всех ДТ)
DECLARATION_GRAPH_NAMES = {
    '1': 'Декларация',
    '2': 'Отправитель/Экспортёр',
    '3': 'Формы',
    '4': 'Отгрузочные спецификации',
    '5': 'Всего товаров',
    '6': 'Всего мест',
    '7': 'Справочный номер',
    '8': 'Получатель',
    '9': 'Лицо, ответственное за финансовое урегулирование',
    '10': 'Страна первого назначения / последнего отправления',
    '11': 'Торгующая страна',
    '12': 'Общая таможенная стоимость',
    '13': 'Поворотная ведомость',
    '14': 'Декларант',
    '15': 'Страна отправления/экспорта',
    '16': 'Страна происхождения',
    '17': 'Страна назначения',
    '18': 'Транспортное средство при отправлении',
    '19': 'Контейнеры',
    '20': 'Условия поставки',
    '21': 'Активное транспортное средство на границе',
    '22': 'Валюта и общая сумма по счёту',
    '23': 'Курс валюты',
    '24': 'Характер сделки',
    '25': 'Вид транспорта на границе',
    '26': 'Вид транспорта в стране',
    '27': 'Место погрузки/разгрузки',
    '28': 'Финансовые и банковские сведения',
    '29': 'Таможенный орган',
    '30': 'Местонахождение товаров',
    '31': 'Маркировка, места, контейнеры',
    '32': 'Номер товара',
    '33': 'Код товара по ТН ВЭД',
    '34': 'Код страны происхождения',
    '35': 'Вес брутто (кг)',
    '36': 'Преференции',
    '37': 'Процедура',
    '38': 'Вес нетто (кг)',
    '39': 'Квота',
    '40': 'Предшествующий документ',
    '41': 'Дополнительная единица измерения',
    '42': 'Цена товара',
    '43': 'Код МОС',
    '44': 'Документы',
    '45': 'Таможенная стоимость',
    '46': 'Стат. стоимость',
    '47': 'Исчисление платежей',
    '48': 'Отсрочка платежа',
    '49': 'Реквизиты склада',
    '51': 'Предполагаемые органы транзита',
    '52': 'Гарантия',
    '53': 'Орган (и страна) назначения',
    '54': 'Место и дата',
    'A': 'Служебные отметки',
    'B': 'Подробности подсчёта',
    'C': 'Служебные отметки декларанта',
    'D': 'Завершение таможенного оформления',
}


def _sorted_graph_codes():
    extra = set(DeclarationGraphExplanation.objects.values_list('graph_code', flat=True))
    return sorted(
        set(DECLARATION_GRAPH_NAMES) | extra,
        key=lambda c: (0, int(c)) if str(c).isdigit() else (1, str(c)),
    )

# Каждая строка — список (код графы, ширина в колонках из 12)
BLANK_FORM_ROWS = [
    [('1', 2), ('2', 6), ('3', 2), ('A', 2)],
    [('4', 2), ('5', 2), ('6', 2), ('7', 6)],
    [('8', 6), ('9', 6)],
    [('11', 2), ('12', 4), ('14', 6)],
    [('15', 3), ('16', 3), ('17', 3), ('18', 3)],
    [('19', 2), ('20', 4), ('21', 6)],
    [('22', 4), ('23', 3), ('24', 2), ('25', 3)],
    [('26', 3), ('29', 3), ('30', 6)],
    [('47', 2), ('48', 2), ('54', 3), ('C', 2), ('D', 3)],
]

BLANK_ITEM_ROWS = [
    [('31', 4), ('32', 1), ('33', 2), ('34', 1), ('35', 1), ('36', 1), ('37', 1), ('38', 1)],
    [('39', 2), ('40', 2), ('41', 2), ('42', 2), ('43', 1), ('44', 1), ('45', 1), ('46', 1)],
]

ITEM_GRAPH_FIELD_MAP = {
    '31': 'description',
    '32': 'item_number',
    '33': 'tnved_code',
    '34': 'country_origin',
    '35': 'gross_weight',
    '36': 'preferences',
    '37': 'procedure',
    '38': 'net_weight',
    '39': 'quota',
    '40': 'prev_document',
    '41': 'additional_unit',
    '42': 'price',
    '43': 'mos_code',
    '44': None,
    '45': 'customs_value',
    '46': 'stat_value',
}


# ============================================================
#  ПРОФИЛЬ
# ============================================================
@login_required
def profile_settings(request):
    profile, created = UserProfile.objects.get_or_create(user=request.user)
    global_settings_obj, _ = GlobalSettings.objects.get_or_create(id=1)

    if request.method == 'POST':
        form = UserProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            profile = form.save(commit=False)

            # Явная проверка чекбокса "Удалить" для картинки декора
            if request.POST.get('sidebar_deco_image-clear') == 'on':
                profile.sidebar_deco_image = None

            profile.save()

            # Сохраняем имя и фамилию пользователя (из формы)
            user = request.user
            user.first_name = form.cleaned_data.get('first_name', '')
            user.last_name = form.cleaned_data.get('last_name', '')
            user.save()

            flash_messages.success(request, 'Настройки профиля сохранены!')
            return redirect('profile_settings')
        else:
            print("FORM ERRORS:", form.errors)
    else:
        form = UserProfileForm(instance=profile)

    my_positions = EmployeePosition.objects.filter(user=request.user).select_related('position')
    my_children = profile.children.all()
    my_deals = Deal.objects.filter(responsible=request.user).order_by('-created_at')

    preset_labels = dict(UserProfile.DECLARATION_LAYOUT_CHOICES)
    global_preset_display = preset_labels.get(global_settings_obj.declaration_layout_preset, '—')

    return render(request, 'crm/profile_settings.html', {
        'form': form,
        'my_positions': my_positions,
        'my_children': my_children,
        'my_deals': my_deals,
        'global_preset_display': global_preset_display,
    })

@login_required
def declaration_layout_settings(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    global_settings_obj, _ = GlobalSettings.objects.get_or_create(id=1)

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'change_preset':
            new_preset = request.POST.get('preset')
            if new_preset in dict(UserProfile.DECLARATION_LAYOUT_CHOICES):
                profile.declaration_layout_preset = new_preset
                profile.save()
                flash_messages.success(request, 'Пресет раскладки изменён.')
            return redirect('declaration_layout_settings')

        elif action == 'save_fields':
            for field_code in DECLARATION_FIELDS.keys():
                is_visible = request.POST.get(f'visible_{field_code}') == 'on'
                width_span = request.POST.get(f'width_{field_code}', 1)
                order = request.POST.get(f'order_{field_code}', 0)

                try:
                    width_span = int(width_span)
                    order = int(order)
                except ValueError:
                    width_span = 1
                    order = 0

                settings_obj, _ = DeclarationFieldSettings.objects.get_or_create(
                    user=request.user, field_code=field_code
                )
                settings_obj.is_visible = is_visible
                settings_obj.width_span = width_span
                settings_obj.order = order
                settings_obj.save()

            flash_messages.success(request, 'Настройки полей сохранены.')
            return redirect('declaration_layout_settings')

    field_settings = {
        fs.field_code: fs for fs in DeclarationFieldSettings.objects.filter(user=request.user)
    }

    fields_data = []
    for code, name in DECLARATION_FIELDS.items():
        fs = field_settings.get(code)
        fields_data.append({
            'code': code,
            'name': name,
            'is_visible': fs.is_visible if fs else True,
            'width_span': fs.width_span if fs else 1,
            'order': fs.order if fs else 0,
        })

    fields_data.sort(key=lambda x: (x['order'], x['code']))

    return render(request, 'crm/declaration_layout_settings.html', {
        'fields': fields_data,
        'current_preset': profile.declaration_layout_preset,
        'global_preset': global_settings_obj.declaration_layout_preset,
        'preset_choices': UserProfile.DECLARATION_LAYOUT_CHOICES,
    })


@login_required
def add_child(request):
    if request.method == 'POST':
        form = ChildForm(request.POST)
        if form.is_valid():
            child = form.save(commit=False)
            child.employee = request.user.profile
            child.save()
            flash_messages.success(request, 'Ребенок добавлен.')
    return redirect('profile_settings')


@login_required
def delete_child(request, child_id):
    child = get_object_or_404(Child, id=child_id, employee=request.user.profile)
    child.delete()
    flash_messages.success(request, 'Запись удалена.')
    return redirect('profile_settings')


# ============================================================
#  ГЛОБАЛЬНЫЕ НАСТРОЙКИ CRM
# ============================================================
@login_required
def global_settings(request):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied

    settings_obj, _ = GlobalSettings.objects.get_or_create(id=1)

    if request.method == 'POST':
        form = GlobalSettingsForm(request.POST, instance=settings_obj)
        if form.is_valid():
            form.save()
            flash_messages.success(request, 'Настройки сохранены!')
            return redirect('global_settings')
    else:
        form = GlobalSettingsForm(instance=settings_obj)

    return render(request, 'crm/global_settings.html', {'form': form})


# ============================================================
#  РАБОЧИЙ СТОЛ
# ============================================================
@login_required
def dashboard(request):
    from datetime import datetime, timedelta
    try:
        from .services_birthdays import ensure_birthday_tasks
        ensure_birthday_tasks(days_ahead=7)
    except Exception:
        pass
    
    # Получаем параметры дат
    period = request.GET.get('period', 'month')
    date_from_str = request.GET.get('date_from')
    date_to_str = request.GET.get('date_to')
    
    today = timezone.now().date()
    
    # Вычисляем период
    if period == 'month':
        start_date = today.replace(day=1)
        end_date = today
    elif period == 'quarter':
        quarter_start_month = (today.month - 1) // 3 * 3 + 1
        start_date = today.replace(month=quarter_start_month, day=1)
        end_date = today
    elif period == 'year':
        start_date = today.replace(month=1, day=1)
        end_date = today
    elif period == 'custom' and date_from_str and date_to_str:
        try:
            start_date = datetime.strptime(date_from_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(date_to_str, '%Y-%m-%d').date()
        except ValueError:
            start_date = today.replace(day=1)
            end_date = today
    else:
        start_date = today.replace(day=1)
        end_date = today

    # Базовый QuerySet
    if request.user.is_superuser or request.user.is_staff:
        deals_qs = Deal.objects.all()
    else:
        deals_qs = Deal.objects.filter(responsible=request.user)

    # Фильтруем по датам
    deals_in_period = deals_qs.filter(created_at__date__gte=start_date, created_at__date__lte=end_date)

    # 1. Общая статистика (карточки)
    total_deals = deals_in_period.count()
    active_deals = deals_in_period.exclude(closing_status__in=['won', 'lost']).count()
    total_amount = deals_in_period.aggregate(Sum('amount'))['amount__sum'] or 0
    recent_deals = deals_in_period.select_related('stage_ref', 'company').order_by('-created_at')[:5]

    # 2. Данные для графика (с суммами)
    chart_labels = []
    chart_counts = []
    chart_sums = []
    
    for stage in PipelineStage.objects.filter(is_active=True).order_by('order'):
        stage_deals = deals_in_period.filter(stage_ref=stage)
        chart_labels.append(stage.name)
        chart_counts.append(stage_deals.count())
        chart_sums.append(float(stage_deals.aggregate(Sum('amount'))['amount__sum'] or 0))

    chart_data = json.dumps({
        'labels': chart_labels, 
        'counts': chart_counts,
        'sums': chart_sums
    })

    user_tasks = Task.objects.filter(assigned_to=request.user, is_completed=False).order_by('due_date')[:10]

    # --- Мои проекты (блок на дашборде) ---
    user_projects = (
        Project.objects.filter(owner=request.user, is_active=True)
        .order_by('order', 'name')[:5]
    )

    broker_contracts = None
    if request.user.is_superuser or request.user.is_staff:
        broker_contracts = BrokerContract.objects.select_related('broker', 'deal').order_by('-created_at')[:10]

    return render(request, 'crm/dashboard.html', {
        'total_deals': total_deals,
        'active_deals': active_deals,
        'total_amount': total_amount,
        'recent_deals': recent_deals,
        'chart_data': chart_data,
        'user_tasks': user_tasks,
        'broker_contracts': broker_contracts,
        'period': period,
        'start_date': start_date.strftime('%Y-%m-%d'),
        'end_date': end_date.strftime('%Y-%m-%d'),
        'user_tasks': user_tasks,
        'user_projects': user_projects,
    })


# ============================================================
#  СПИСОК СДЕЛОК И ВОРОНКА (ОБЪЕДИНЕННЫЕ)
# ============================================================
@login_required
def deals_view(request):
    """Отображает сделки в виде списка или канбана в зависимости от параметра view."""
    view_type = request.GET.get('view', 'kanban')
    show_archive = request.GET.get('archive') == '1'
    
    if request.user.is_superuser or request.user.is_staff:
        deals_qs = Deal.objects.select_related('stage_ref', 'company', 'responsible').all()
    else:
        deals_qs = Deal.objects.select_related('stage_ref', 'company', 'responsible').filter(responsible=request.user)
        show_archive = False 

    if not show_archive:
        deals_qs = deals_qs.exclude(closing_status__in=['won', 'lost'])
        
    search = request.GET.get('search', '').strip()
    if search:
        deals_qs = deals_qs.filter(
            Q(index__icontains=search) | 
            Q(title__icontains=search) | 
            Q(company__name__icontains=search)
        )
        
    responsible_id = request.GET.get('responsible')
    if responsible_id:
        deals_qs = deals_qs.filter(responsible_id=responsible_id)

    if view_type == 'kanban':
        # --- ЛОГИКА ДЛЯ КАНБАНА ---
        
        # 1. Ищем этап "Неразобранное" (он должен быть всегда)
        unassigned_stage = PipelineStage.objects.filter(name__icontains="Неразобранное").first()
        
        # 2. Получаем сообщения без сделки
        unassigned_messages = Message.objects.filter(deal__isnull=True, direction='in', is_rejected=False).select_related('channel').order_by('-created_at')[:20]

        # 3. Получаем этапы
        if show_archive:
            stages_qs = PipelineStage.objects.filter(is_active=True).order_by('order')
        else:
            stages_qs = PipelineStage.objects.filter(is_active=True).exclude(
                name__icontains="Закрыт"
            ).exclude(
                name__icontains="Отказ"
            ).order_by('order')

        # 4. Группируем сделки по этапам
        deals_by_stage = {stage.id: [] for stage in stages_qs}
        unassigned_deals = [] # Сделки, у которых нет этапа

        for deal in deals_qs:
            if deal.stage_ref_id and deal.stage_ref_id in deals_by_stage:
                deals_by_stage[deal.stage_ref_id].append(deal)
            else:
                unassigned_deals.append(deal)

        # 5. Формируем board
        board = []
        
        # Сначала добавляем "Неразобранное"
        if unassigned_stage and not show_archive:
            board.append({
                'stage': unassigned_stage,
                'deals': [],
                'messages': unassigned_messages,
                'is_unassigned': True,
            })
        
        # Потом остальные этапы
        for s in stages_qs:
            # Пропускаем "Неразобранное", так как мы его уже добавили
            if unassigned_stage and s.id == unassigned_stage.id and not show_archive:
                continue
                
            board.append({
                'stage': s,
                'deals': deals_by_stage.get(s.id, []),
                'messages': [],
                'is_unassigned': False,
            })

        return render(request, 'crm/deals.html', {
            'view_type': 'kanban',
            'stages': stages_qs,
            'board': board,
            'unassigned_deals': unassigned_deals,
            'search_query': search,
            'responsibles': User.objects.filter(is_active=True),
            'show_archive': show_archive,
        })
    
    else:
        # --- ЛОГИКА ДЛЯ СПИСКА ---
        deals_qs = deals_qs.order_by('-created_at')
        
        return render(request, 'crm/deals.html', {
            'view_type': 'list',
            'deals': deals_qs,
            'search_query': search,
            'responsibles': User.objects.filter(is_active=True),
            'show_archive': show_archive,
        })


@login_required
def update_deal_stage(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Только POST'}, status=405)
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({'status': 'error'}, status=400)

    deal_id = data.get('deal_id')
    new_stage_id = data.get('stage_id')

    if not deal_id or not new_stage_id:
        return JsonResponse({'status': 'error', 'message': 'Неверные параметры'}, status=400)

    deal = get_object_or_404(Deal, id=deal_id)
    if not request.user.is_superuser and deal.responsible != request.user:
        return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)

    new_stage = get_object_or_404(PipelineStage, id=new_stage_id, is_active=True)
    old_stage = deal.stage_ref

    if old_stage != new_stage:
        deal.stage_ref = new_stage
        deal.save(update_fields=['stage_ref'])
        
        DealHistory.objects.create(
            deal=deal, user=request.user,
            field_name="Этап",
            old_value=old_stage.name if old_stage else "—",
            new_value=new_stage.name,
        )
        
        create_tasks_for_stage(deal, new_stage, request.user)

    return JsonResponse({'status': 'success', 'stage_id': new_stage.id, 'stage_name': new_stage.name})


# ============================================================
#  КАРТОЧКА СДЕЛКИ
# ============================================================
def _attach_other_deal(link, deal):
    """Добавляет к связи вторую сделку относительно текущей (для шаблона)."""
    link.other_deal = link.get_other(deal)
    return link


@login_required
def deal_detail(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    # Ищем договор для этой компании (клиента)
    client_contract = BrokerContract.objects.filter(company=deal.company).first()
    if not client_contract and deal.company:
        # Если не нашли по компании, ищем по старой логике (по сделке)
        client_contract = BrokerContract.objects.filter(deal__company=deal.company).first()

    is_responsible = deal.responsible == request.user
    is_task_assignee = deal.tasks.filter(assigned_to=request.user).exists()

    # Проверка прав: суперпользователь, ответственный или исполнитель задачи
    if not request.user.is_superuser and not is_responsible and not is_task_assignee:
        return redirect('dashboard')

    task_form = TaskForm()
    doc_form = DocumentForm()
    calc_form = CalculationForm()
    contact_form = ContactForm()
    calc_result = None

    if request.method == 'POST':
        if 'add_task' in request.POST:
            task_form = TaskForm(request.POST)
            if task_form.is_valid():
                assigned_to = task_form.cleaned_data.get('assigned_to')
                if assigned_to and not can_assign_task(request.user, assigned_to):
                    flash_messages.error(request, 'У вас нет прав ставить задачи этому сотруднику.')
                    return redirect('deal_detail', deal_id=deal.id)
                task = task_form.save(commit=False)
                task.deal = deal
                task.assigned_by = request.user
                task.save()
                return redirect('deal_detail', deal_id=deal.id)

        elif 'add_document' in request.POST:
            doc_form = DocumentForm(request.POST, request.FILES)
            if doc_form.is_valid():
                uploaded_file = request.FILES.get('file')
                if uploaded_file and deal.documents.filter(file__icontains=uploaded_file.name).exists():
                    flash_messages.warning(request, 'Этот файл уже загружен в сделку.')
                    return redirect('deal_detail', deal_id=deal.id)
                doc = doc_form.save(commit=False)
                doc.deal = deal
                doc.uploaded_by = request.user
                doc.save()
                return redirect('deal_detail', deal_id=deal.id)

        elif 'add_contact' in request.POST:
            contact_form = ContactForm(request.POST)
            if contact_form.is_valid():
                contact = contact_form.save(commit=False)
                contact.company = deal.company
                contact.save()
                return redirect('deal_detail', deal_id=deal.id)

        elif 'calculate' in request.POST:
            calc_form = CalculationForm(request.POST)
            if calc_form.is_valid():
                data = calc_form.cleaned_data
                calc = CustomsCalculator()
                calc_result = calc.calculate(
                    tnved_code=data['tnved_code'],
                    customs_value=data['customs_value'],
                    currency=data['currency'],
                    weight_kg=data['weight_kg'] or 0,
                    duty_type=data['duty_type'],
                    duty_rate=data['duty_rate'],
                    vat_rate=data['vat_rate'],
                )
                CalculationHistory.objects.create(
                    deal=deal, tnved_code=data['tnved_code'],
                    customs_value=calc_result['customs_value_rub'], currency="RUB",
                    duty=calc_result['duty'], vat=calc_result['vat'],
                    total_payments=calc_result['total_payments'],
                )

        elif 'save_notes' in request.POST:
            new_notes = (request.POST.get('notes') or '').strip()
            if new_notes != (deal.notes or ''):
                old = deal.notes or '—'
                deal.notes = new_notes
                deal.save(update_fields=['notes'])
                DealHistory.objects.create(
                    deal=deal,
                    user=request.user,
                    field_name="Пояснения",
                    old_value=old[:200],
                    new_value=new_notes[:200],
                )
                flash_messages.success(request, 'Пояснения сохранены.')
            return redirect('deal_detail', deal_id=deal.id)

    # Считаем прогресс по чек-листу документов
    # Берем тип из GET-параметра (если нажали кнопку), иначе — из базы (если возвращаемся)
    # Определяем тип чек-листа по умолчанию в зависимости от типа работы
    default_op = 'import'
    if deal.work_type == 'SERT':
        default_op = 'certification'
    elif deal.work_type == 'KTS':
        default_op = 'customs_value'
    elif deal.work_type == 'UR':
        default_op = 'legal'
    # для DT (декларирование) и остальных — import/export

    current_op = request.GET.get('op', deal.checklist_type or default_op)
    # Если тип пришел из GET-параметра, сохраняем его в сделку
    if request.GET.get('op') and deal.checklist_type != current_op:
        deal.checklist_type = current_op
        deal.save(update_fields=['checklist_type'])
       
    checklist_items = deal.checklist.filter(operation_type=current_op)
    total_checklist = checklist_items.count()
    received_checklist = checklist_items.filter(is_received=True).count()
    
    if total_checklist > 0:
        progress_percent = int((received_checklist / total_checklist) * 100)
    else:
        progress_percent = 0

    # Проверяем права на выставление счетов
    can_add_invoice = False
    if request.user.is_superuser or request.user.is_staff:
        can_add_invoice = True
    elif request.user.groups.filter(name__in=['finance', 'director', 'ved_manager']).exists():
        can_add_invoice = True

    deal.messages.filter(direction='in', is_read=False).update(is_read=True)
    messages_list = deal.messages.select_related('channel', 'author', 'contact').annotate(
        has_reply=Exists(reply_exists_subquery())
    ).order_by('-created_at')
    for msg in messages_list:
        msg.attachments = _normalize_attachments(msg.attachments)
        msg.attachments_json = json.dumps(msg.attachments, ensure_ascii=False)

    # Варианты чатов для ответа: уникальные входящие external_chat_id по сделке
    reply_chat_options = []
    seen = set()
    for m in deal.messages.filter(direction='in').exclude(external_chat_id__isnull=True).exclude(external_chat_id='').select_related('channel', 'contact').order_by('-created_at'):
        key = (m.channel_id, m.external_chat_id)
        if key in seen:
            continue
        seen.add(key)
        label = m.contact.full_name if m.contact and m.contact.full_name else (m.sender or m.external_chat_id)
        chat_type = (m.chat_type or '').strip()
        is_group = chat_type in ('telegroup', 'whatsgroup', 'maxgroup', 'group') or str(m.external_chat_id).startswith('-')
        reply_chat_options.append({
            'channel_id': m.channel_id,
            'channel_name': m.channel.name if m.channel else '',
            'channel_type': m.channel.channel_type if m.channel else '',
            'chat_id': m.external_chat_id,
            'chat_type': chat_type,
            'label': label,
            'is_group': is_group,
        })
    # Предпочитаем групповой чат, иначе последний входящий
    preferred = next((o for o in reply_chat_options if o['is_group']), None)
    last_in_msg = deal.messages.filter(direction='in').order_by('-created_at').first()
    last_recipient = (preferred or (reply_chat_options[0] if reply_chat_options else {})).get('chat_id') or (last_in_msg.external_chat_id if last_in_msg else '') or (last_in_msg.sender if last_in_msg else '')

    documents_list = deal.documents.all().order_by('-uploaded_at')
    for doc in documents_list:
        doc.yandex_web_url = ydisk.disk_web_url(doc.yandex_path) if doc.yandex_path else ''
        doc.has_local_copy = ydisk.local_copy_exists(doc)

    from .models import DealPaymentCalculation
    calc_direction = current_op if current_op in ('import', 'export') else 'import'
    payment_calc = DealPaymentCalculation.objects.filter(deal=deal, direction=calc_direction).first()
    payment_calc_totals = (payment_calc.result or {}).get('totals') if payment_calc else None
    required_docs = list(
        deal.checklist.filter(operation_type=calc_direction, is_required=True)
        .order_by('order', 'id')
        .values_list('name', flat=True)
    )
    try:
        gs = GlobalSettings.objects.get_settings()
        is_calculator_enabled = gs.is_module_enabled('calculator')
    except Exception:
        is_calculator_enabled = True

    return render(request, 'crm/deal_detail.html', {
        'deal': deal,
        'tasks': deal.tasks.all().order_by('is_completed', 'due_date'),
        'documents': documents_list,
        'yandex_disk_configured': ydisk.is_configured(),
        'yandex_deal_folder_url': ydisk.disk_web_url(ydisk.deal_folder_path(deal)) if ydisk.is_configured() else '',
        'form': task_form,
        'doc_form': doc_form,
        'calc_form': calc_form,
        'calc_result': calc_result,
        'calc_history': deal.calculations.all().order_by('-created_at'),
        'contact_form': contact_form,
        'contacts': deal.company.contacts.all(),
        'checklist': checklist_items,
        'total_checklist': total_checklist,
        'received_checklist': received_checklist,
        'progress_percent': progress_percent,
        'can_add_invoice': can_add_invoice,
        'client_contract': client_contract,
        'current_op': current_op,
        'messages_list': messages_list,
        'reply_chat_options': reply_chat_options,
        'last_recipient': last_recipient,
        'channels': Channel.objects.filter(is_active=True).order_by('channel_type', 'name'),
        'deal_links': [
            _attach_other_deal(link, deal) for link in DealLink.objects.filter(
                Q(from_deal=deal) | Q(to_deal=deal)
            ).select_related('from_deal', 'from_deal__company', 'to_deal', 'to_deal__company')
        ],
        'is_calculator_enabled': is_calculator_enabled,
        'payment_calc': payment_calc,
        'payment_calc_totals': payment_calc_totals,
        'required_docs': required_docs,
        'calc_direction': calc_direction,
    })


# ============================================================
#  СОЗДАНИЕ / РЕДАКТИРОВАНИЕ СДЕЛКИ
# ============================================================
@login_required
def deal_create(request):
    preselected_company = None
    if request.method == 'POST':
        form = DealForm(request.POST)
        if form.is_valid():
            deal = form.save(commit=False)
            if not deal.responsible:
                deal.responsible = request.user
            # 1. Ищем этап "Новый заказ" (без учета регистра и лишних пробелов)
            first_stage = PipelineStage.objects.filter(
                name__iregex=r'^\s*Новый заказ\s*$', 
                is_active=True
            ).first()
            
            # 2. Если не нашли (или это не ручная сделка), берем этап "Неразобранное" только если нет ответственного
            if not first_stage and not deal.responsible:
                first_stage = PipelineStage.objects.filter(name__icontains="Неразобранное", is_active=True).first()
            
            # 3. Если всё равно пусто — берем самый первый этап по порядку
            if not first_stage:
                first_stage = PipelineStage.objects.filter(is_active=True).order_by('order').first()
                
            deal.stage_ref = first_stage
            
            try:
                deal.save()
                create_default_checklist(deal)
                return redirect('deal_detail', deal_id=deal.id)
            except IntegrityError:
                # Если поймали ошибку уникальности индекса
                form.add_error(None, f"Сделка с номером {deal.index} уже существует. Пожалуйста, обновите страницу и попробуйте снова.")
                # Возвращаемся на страницу создания, чтобы пользователь видел ошибку
                return render(request, 'crm/deal_create.html', {
                    'form': form,
                    'preselected_company': None,
                })
            
    else:
        form = DealForm()
        form.initial['responsible'] = request.user
        company_id = request.GET.get('company')
        if company_id and company_id.isdigit():
            preselected_company = Company.objects.filter(id=company_id).first()
            if preselected_company:
                form.initial['company'] = preselected_company.id

    return render(request, 'crm/deal_create.html', {
        'form': form,
        'preselected_company': preselected_company,
    })


@login_required
def deal_edit(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    if not request.user.is_superuser and deal.responsible != request.user:
        return redirect('dashboard')

    if request.method == 'POST':
        form = DealEditForm(request.POST, instance=deal)
        if form.is_valid():
            old_data = {
                'title': deal.title,
                'company': deal.company.name,
                'work_type': deal.get_work_type_display(),
                'amount': str(deal.amount),
                'responsible': deal.responsible.username if deal.responsible else "—",
                'stage': deal.stage_ref.name if deal.stage_ref else "—",
                'dt_number': deal.dt_number or "—",
                'result_code': deal.get_result_code_display() if deal.result_code else "—",
            }
            old_stage = deal.stage_ref
            # Сохраняем форму, но не перезаписываем даты, если они пустые
            updated_deal = form.save(commit=False)
            
            # Если дата начала не указана, оставляем старую
            if not updated_deal.start_date:
                updated_deal.start_date = deal.start_date
            # Если дата завершения не указана, оставляем старую
            if not updated_deal.end_date:
                updated_deal.end_date = deal.end_date

            try:
                updated_deal.save()
            except IntegrityError:
                form.add_error(None, f"Сделка с номером {updated_deal.index} уже существует. Измените номер вручную.")
                return render(request, 'crm/deal_edit.html', {
                    'form': form, 
                    'deal': deal
                })

            updated_deal.save()
            # --- НОВАЯ ЛОГИКА ЗАВЕРШЕНИЯ ПО КОДУ ДТ ---
            if updated_deal.dt_number:
                if not updated_deal.result_code:
                    flash_messages.warning(request, 'Указан номер ДТ, но не выбран код завершения. Пожалуйста, укажите код (10, 12 или 90).')
                else:
                    # Код 10 - Выпуск разрешен
                    if updated_deal.result_code == '10':
                        updated_deal.closing_status = 'won'
                        updated_deal.end_date = timezone.now().date()
                        
                        # Ищем этап "Закрытие" или "Закрыта"
                        closed_stage = PipelineStage.objects.filter(name__icontains="Закрыт").first()
                        if not closed_stage:
                            closed_stage = PipelineStage.objects.filter(name__icontains="Реализован").first()
                        
                        if closed_stage:
                            updated_deal.stage_ref = closed_stage
                        
                        updated_deal.save(update_fields=['closing_status', 'end_date', 'stage_ref'])
                        
                        DealHistory.objects.create(
                            deal=updated_deal, user=request.user,
                            field_name="Статус", old_value="В работе", new_value="Успешно (Код 10)",
                        )
                        flash_messages.success(request, 'Сделка успешно завершена (Выпуск разрешен).')

                    # Код 12 - Выпуск с обеспечением
                    elif updated_deal.result_code == '12':
                        updated_deal.end_date = timezone.now().date()
                        updated_deal.closing_status = 'won'
                        
                        # Ищем этап "Закрытие"
                        closed_stage = PipelineStage.objects.filter(name__icontains="Закрыт").first()
                        if closed_stage:
                            updated_deal.stage_ref = closed_stage
                            
                        updated_deal.save(update_fields=['end_date', 'closing_status', 'stage_ref'])
                        
                        # Создаем задачу на предоставление документов
                        task_exists = Task.objects.filter(deal=updated_deal, description__icontains="Предоставить документы таможне").exists()
                        if not task_exists:
                            deadline = updated_deal.security_deadline or (timezone.now().date() + datetime.timedelta(days=30))
                            Task.objects.create(
                                deal=updated_deal,
                                description=f"Предоставить документы таможне (Сумма обеспечения: {updated_deal.security_amount or 0} ₽) до {deadline}",
                                due_date=timezone.now() + datetime.timedelta(days=3),
                                assigned_to=updated_deal.responsible or request.user,
                                assigned_by=request.user,
                            )
                        
                        # --- ПРОВЕРКА НА КТС ---
                        settings_obj, _ = GlobalSettings.objects.get_or_create(id=1)
                        kts_limit = float(settings_obj.kts_limit or 0)
                        amount = float(updated_deal.amount or 0)
                        
                        if amount > kts_limit:
                            # Создаем новую сделку по КТС
                            first_stage = PipelineStage.objects.filter(is_active=True).order_by('order').first()
                            new_deal = Deal.objects.create(
                                title=f"КТС по сделке {updated_deal.index}",
                                company=updated_deal.company,
                                work_type='KTS',
                                amount=amount,
                                responsible=updated_deal.responsible,
                                stage_ref=first_stage,
                            )
                            
                            # Задача на новую сделку
                            Task.objects.create(
                                deal=new_deal,
                                description=f"Сделать КТС (Сумма: {amount} ₽)",
                                due_date=timezone.now() + datetime.timedelta(days=3),
                                assigned_to=updated_deal.responsible,
                                assigned_by=request.user,
                            )
                            
                            # Задача на текущую сделку (контроль)
                            Task.objects.create(
                                deal=updated_deal,
                                description=f"Проконтролировать КТС (Новая сделка: {new_deal.index})",
                                due_date=timezone.now() + datetime.timedelta(days=1),
                                assigned_to=updated_deal.responsible,
                                assigned_by=request.user,
                            )
                            
                            flash_messages.warning(request, f'Сумма превышает лимит КТС. Создана сделка {new_deal.index}.')
                        # --- КОНЕЦ ПРОВЕРКИ ---

                        # Запись в историю
                        DealHistory.objects.create(
                            deal=updated_deal, user=request.user,
                            field_name="Статус", old_value="В работе", new_value="Успешно (Код 12)",
                        )
                        flash_messages.success(request, 'Сделка закрыта (Выпуск с обеспечением). Создана задача на предоставление документов.')

                    # Код 90 - Отказ в выпуске
                    elif updated_deal.result_code == '90':
                        updated_deal.closing_status = 'lost'
                        updated_deal.end_date = timezone.now().date()
                        
                        # Ищем этап "Отказ" и переводим на него
                        lost_stage = PipelineStage.objects.filter(name__icontains="Отказ").first()
                        if lost_stage:
                            updated_deal.stage_ref = lost_stage
                            
                        updated_deal.save(update_fields=['closing_status', 'end_date', 'stage_ref'])
                        
                        DealHistory.objects.create(
                            deal=updated_deal, user=request.user,
                            field_name="Статус", old_value="В работе", new_value="Провалена (Код 90)",
                        )
                        flash_messages.error(request, 'Сделка провалена (Отказ в выпуске).')
            # --- КОНЕЦ НОВОЙ ЛОГИКИ ---

            if old_stage != updated_deal.stage_ref:
                create_tasks_for_stage(updated_deal, updated_deal.stage_ref, request.user)
                
            settings_obj, _ = GlobalSettings.objects.get_or_create(id=1)
            if updated_deal.work_type == 'KTS' and updated_deal.amount > settings_obj.kts_limit:
                task_exists = Task.objects.filter(deal=updated_deal, description__icontains="Сделать КТС").exists()
                if not task_exists:
                    Task.objects.create(
                        deal=updated_deal,
                        description=f"Сделать КТС (Сумма сделки: {updated_deal.amount} ₽)",
                        due_date=timezone.now() + datetime.timedelta(days=3),
                        assigned_to=updated_deal.responsible or request.user,
                    )
                    flash_messages.warning(request, 'Внимание! Сумма сделки по КТС превышает лимит. Создана задача.')

            new_data = {
                'title': updated_deal.title,
                'company': updated_deal.company.name,
                'work_type': updated_deal.get_work_type_display(),
                'amount': str(updated_deal.amount),
                'responsible': updated_deal.responsible.username if updated_deal.responsible else "—",
                'stage': updated_deal.stage_ref.name if updated_deal.stage_ref else "—",
                'dt_number': updated_deal.dt_number or "—",
                'result_code': updated_deal.get_result_code_display() if updated_deal.result_code else "—",
            }
            for field, (old_val, new_val) in zip(old_data.keys(), zip(old_data.values(), new_data.values())):
                if old_val != new_val:
                    DealHistory.objects.create(
                        deal=updated_deal, user=request.user,
                        field_name=field, old_value=old_val, new_value=new_val,
                    )
            return redirect('deal_detail', deal_id=deal.id)
    else:
        form = DealEditForm(instance=deal)

    return render(request, 'crm/deal_edit.html', {
        'form': form, 'deal': deal,
    })

@login_required
def update_result_code(request, deal_id):
    if request.method != 'POST':
        return JsonResponse({'status': 'error'}, status=405)
    try:
        data = json.loads(request.body)
        new_code = data.get('result_code')
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({'status': 'error'}, status=400)

    deal = get_object_or_404(Deal, id=deal_id)
    if not request.user.is_superuser and deal.responsible != request.user:
        return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)
    
    old_code_display = deal.get_result_code_display() if deal.result_code else "—"
    
    deal.result_code = new_code
    update_fields = ['result_code']
    
    # Логика автоматического закрытия/перехода по воронке
    if new_code == '10':
        # Выпуск разрешен — успешно
        deal.closing_status = 'won'
        deal.end_date = timezone.now().date()
        update_fields.extend(['closing_status', 'end_date'])
        
        # Переводим на этап "Закрыта" / "Успешно реализована"
        closed_stage = PipelineStage.objects.filter(name__icontains="Закрыт").first()
        if not closed_stage:
            closed_stage = PipelineStage.objects.filter(name__icontains="Реализован").first()
        if closed_stage:
            deal.stage_ref = closed_stage
            update_fields.append('stage_ref')
        
    elif new_code == '12':
        # Выпуск с обеспечением — тоже успешно, но нужны документы
        deal.closing_status = 'won'
        deal.end_date = timezone.now().date()
        update_fields.extend(['closing_status', 'end_date'])
        
        closed_stage = PipelineStage.objects.filter(name__icontains="Закрыт").first()
        if closed_stage:
            deal.stage_ref = closed_stage
            update_fields.append('stage_ref')
        
        # Создаём задачу на предоставление документов (если ещё нет)
        task_exists = Task.objects.filter(
            deal=deal, 
            description__icontains="Предоставить документы таможне"
        ).exists()
        if not task_exists:
            deadline = deal.security_deadline or (timezone.now().date() + datetime.timedelta(days=30))
            Task.objects.create(
                deal=deal,
                description=f"Предоставить документы таможне (Сумма обеспечения: {deal.security_amount or 0} ₽) до {deadline}",
                due_date=timezone.now() + datetime.timedelta(days=3),
                assigned_to=deal.responsible or request.user,
                assigned_by=request.user,
            )
        
    elif new_code == '90':
        # Отказ в выпуске — провалена
        deal.closing_status = 'lost'
        deal.end_date = timezone.now().date()
        update_fields.extend(['closing_status', 'end_date'])
        
        # Переводим на этап "Отказ"
        lost_stage = PipelineStage.objects.filter(name__icontains="Отказ").first()
        if lost_stage:
            deal.stage_ref = lost_stage
            update_fields.append('stage_ref')
    
    else:
        # Код очищен — возвращаем в работу
        if deal.closing_status != 'open':
            deal.closing_status = 'open'
            update_fields.append('closing_status')
    
    deal.save(update_fields=update_fields)
    
    # Записываем в историю
    DealHistory.objects.create(
        deal=deal, user=request.user,
        field_name="Код завершения",
        old_value=old_code_display,
        new_value=deal.get_result_code_display() if deal.result_code else "—",
    )
    
    return JsonResponse({
        'status': 'success', 
        'display': deal.get_result_code_display() if deal.result_code else "—",
        'closing_status': deal.get_closing_status_display(),
        'redirect': True  # флаг для JS, чтобы перезагрузить страницу
    })



# ============================================================
#  ЗАДАЧИ
# ============================================================
@login_required
def toggle_task(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Только POST'}, status=405)
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Некорректный JSON'}, status=400)

    task_id = data.get('task_id')
    task_result = data.get('result', '')  # результат из JS

    if not task_id:
        return JsonResponse({'status': 'error', 'message': 'task_id обязателен'}, status=400)

    try:
        task = Task.objects.get(id=task_id)
    except Task.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Задача не найдена'}, status=404)

    # --- Права: суперпользователь / ответственный по сделке / исполнитель / постановщик ---
    if not request.user.is_superuser:
        if task.deal:
            if task.deal.responsible != request.user and task.assigned_to != request.user and task.assigned_by != request.user:
                return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)
        else:
            # личная задача (deal=None) — исполнитель или постановщик
            if task.assigned_to != request.user and task.assigned_by != request.user:
                return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)

    # --- Переключаем выполнение ---
    task.is_completed = not task.is_completed
    if task.is_completed and task_result:
        task.result = task_result
    elif not task.is_completed:
        task.result = None

    task.save(update_fields=['is_completed', 'result'])

    # --- Повторяющаяся задача: при выполнении создаём следующую ---
    if task.is_completed and task.recurrence and task.recurrence != 'none':
        delta_map = {
            'daily': relativedelta(days=1),
            'weekly': relativedelta(weeks=1),
            'monthly': relativedelta(months=1),
        }
        delta = delta_map.get(task.recurrence)
        if delta:
            Task.objects.create(
                description=task.description,
                due_date=task.due_date + delta,
                task_type=task.task_type,
                assigned_to=task.assigned_to,
                assigned_by=task.assigned_by,
                deal=task.deal,
                is_personal=task.is_personal,
                recurrence=task.recurrence,
            )

    # --- Всегда возвращаем ответ (и для повторяющихся, и для обычных) ---
    return JsonResponse({'status': 'success', 'is_completed': task.is_completed})


@login_required
def toggle_checklist_item(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Только POST'}, status=405)
    try:
        data = json.loads(request.body)
        item_id = data.get('item_id')
        item = DocumentChecklistItem.objects.get(id=item_id)

        if not request.user.is_superuser and item.deal.responsible != request.user:
            return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)

        item.is_received = not item.is_received
        item.save(update_fields=['is_received'])
        
        DealHistory.objects.create(
            deal=item.deal, user=request.user,
            field_name="Документ",
            old_value="Не собран" if item.is_received else "Собран",
            new_value="Собран" if item.is_received else "Не собран",
        )
        
        # НОВОЕ: проверяем триггеры
        from .services_triggers import process_triggers
        fired = process_triggers(item.deal, user=request.user)
        
        return JsonResponse({
            'status': 'success', 
            'is_received': item.is_received,
            'triggers_fired': fired,  # список сработавших триггеров
        })
    except DocumentChecklistItem.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Не найдено'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

@login_required
def projects_list(request):
    projects = Project.objects.filter(owner=request.user).order_by('order', 'name')
    return render(request, 'crm/projects_list.html', {'projects': projects})


@login_required
def project_detail(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    if not (request.user.is_superuser or project.owner == request.user):
        raise PermissionDenied

    tasks = Task.objects.filter(project=project).select_related('assigned_to', 'deal').order_by('-due_date')
    todo_tasks = tasks.filter(is_completed=False)
    done_tasks = tasks.filter(is_completed=True)

    if request.method == 'POST' and 'add_note' in request.POST:
        text = (request.POST.get('text') or '').strip()
        if text:
            ProjectNote.objects.create(project=project, author=request.user, text=text)
        return redirect('project_detail', project_id=project.id)

    return render(request, 'crm/project_detail.html', {
        'project': project,
        'tasks': tasks,
        'todo_tasks': todo_tasks,
        'done_tasks': done_tasks,
        'progress': project.progress,
    })


@login_required
def project_create(request):
    if request.method == 'POST':
        form = ProjectForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.owner = request.user
            project.save()
            flash_messages.success(request, 'Проект создан.')
            return redirect('project_detail', project_id=project.id)
    else:
        form = ProjectForm()
    return render(request, 'crm/project_form.html', {'form': form, 'title': 'Новый проект'})


@login_required
def project_edit(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    if not (request.user.is_superuser or project.owner == request.user):
        raise PermissionDenied

    if request.method == 'POST':
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            flash_messages.success(request, 'Проект сохранён.')
            return redirect('project_detail', project_id=project.id)
    else:
        form = ProjectForm(instance=project)
    return render(request, 'crm/project_form.html', {'form': form, 'title': 'Редактировать проект'})


# ============================================================
#  КОМПАНИИ
# ============================================================
@login_required
def company_create(request):
    next_url = request.GET.get('next') or request.POST.get('next')
    message_id = request.GET.get('message_id') or request.POST.get('message_id')
    
    if request.method == 'POST':
        form = CompanyForm(request.POST)
        if form.is_valid():
            company = form.save()
            
            # Если пришли из создания сделки из сообщения
            if next_url == 'create_deal_from_message' and message_id:
                return redirect(f"{reverse('create_deal_from_message', args=[message_id])}?company={company.id}")
            
            # Если пришли из реестра
            if next_url == 'registry':
                return redirect(f"{reverse('deal_registry')}?tab=clients")
            
            # По умолчанию — на создание сделки
            return redirect(f"{reverse('deal_create')}?company={company.id}")
    else:
        form = CompanyForm()
        
    return render(request, 'crm/company_form.html', {
        'form': form, 
        'company': None,
        'next_url': next_url,
        'message_id': message_id,
    })


@login_required
def company_edit(request, company_id):
    company = get_object_or_404(Company, id=company_id)
    if not request.user.is_superuser and not company.deals.filter(responsible=request.user).exists():
        return redirect('dashboard')

    if request.method == 'POST':
        form = CompanyForm(request.POST, instance=company)
        if form.is_valid():
            # Сохраняем форму в память, но пока не пишем в БД
            updated_company = form.save(commit=False)
            
            # ПРОВЕРКА: если пользователь не ввел новый пароль, оставляем старый
            # (cleaned_data.get('fts_password') вернет пустую строку, если поле пустое)
            if not form.cleaned_data.get('fts_password'):
                updated_company.fts_password = company.fts_password
                
            # Теперь сохраняем в БД
            updated_company.save()
            
            # Дальнейшая логика редиректов (осталась без изменений)
            next_deal_id = request.POST.get('next_deal_id')
            if next_deal_id and next_deal_id.isdigit():
                next_deal = Deal.objects.filter(id=next_deal_id, company=company).first()
                if next_deal and (request.user.is_superuser or next_deal.responsible == request.user):
                    return redirect('deal_detail', deal_id=next_deal.id)
            first_deal = company.deals.first()
            if first_deal:
                return redirect('deal_detail', deal_id=first_deal.id)
            return redirect('deals')
    else:
        form = CompanyForm(instance=company)

    return render(request, 'crm/company_form.html', {'form': form, 'company': company})


@login_required
def company_detail(request, company_id):
    company = get_object_or_404(Company, id=company_id)
    if not request.user.is_superuser and not company.deals.filter(responsible=request.user).exists():
        return redirect('dashboard')
    return render(request, 'crm/company_detail.html', {
        'company': company,
        'deals': company.deals.all().order_by('-created_at'),
        'contacts': company.contacts.all(),
    })


# ============================================================
#  API
# ============================================================
@login_required
def api_get_company(request):
    inn = (request.GET.get('inn') or '').strip()
    if not inn:
        return JsonResponse({'success': False, 'error': 'ИНН не указан'}, status=400)
    if not (len(inn) in (10, 12) and inn.isdigit()):
        return JsonResponse({'success': False, 'error': 'ИНН должен содержать 10 или 12 цифр'}, status=400)

    data = get_company_by_inn(inn)
    if data:
        return JsonResponse({
            'success': True, 
            'name': data.get('name'),
            'short_name': data.get('short_name'),
            'kpp': data.get('kpp'), 
            'ogrn': data.get('ogrn'),
            'address': data.get('address'),
            'director_name': data.get('director_name'),
            'director_post': data.get('director_post'),
            'status': data.get('status'),
            'email': data.get('email'),
            'phone': data.get('phone'),
        })
    return JsonResponse({'success': False, 'error': 'Не найдено'}, status=404)


@login_required
def toggle_payment(request):
    if not (request.user.is_superuser or request.user.is_staff):
        return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Только POST'}, status=405)
    try:
        data = json.loads(request.body)
        deal_id = data.get('deal_id')
        if not deal_id:
            return JsonResponse({'status': 'error', 'message': 'deal_id обязателен'}, status=400)
        deal = Deal.objects.get(id=deal_id)
        old_status = deal.is_paid
        deal.is_paid = not old_status
        deal.save(update_fields=['is_paid'])
        
        DealHistory.objects.create(
            deal=deal, user=request.user, field_name="Оплата",
            old_value="Оплачено" if old_status else "Не оплачено",
            new_value="Не оплачено" if old_status else "Оплачено",
        )
        
        # НОВОЕ: проверяем триггеры
        from .services_triggers import process_triggers
        fired = process_triggers(deal, user=request.user)
        
        return JsonResponse({'status': 'success', 'is_paid': deal.is_paid, 'triggers_fired': fired,})
    except Deal.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Сделка не найдена'}, status=404)
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Некорректный JSON'}, status=400)


# ============================================================
#  ЖУРНАЛ УЧЁТА
# ============================================================
@login_required
def _render_work_log(request, active_tab='summary'):
    """Отрисовка журнала работ (используется внутри Реестра)."""
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied

    if active_tab == 'history':
        history_qs = DealHistory.objects.select_related('deal', 'deal__company', 'user').all()
        deal_index = request.GET.get('deal_index')
        if deal_index: history_qs = history_qs.filter(deal__index__icontains=deal_index)
        field_name = request.GET.get('field')
        if field_name: history_qs = history_qs.filter(field_name=field_name)
        user_id = request.GET.get('user')
        if user_id: history_qs = history_qs.filter(user_id=user_id)
        date_from = request.GET.get('date_from')
        if date_from: history_qs = history_qs.filter(changed_at__date__gte=date_from)
        date_to = request.GET.get('date_to')
        if date_to: history_qs = history_qs.filter(changed_at__date__lte=date_to)

        if request.GET.get('export') == 'excel':
            try:
                response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
                response['Content-Disposition'] = 'attachment; filename="history_log.csv"'
                writer = csv.writer(response, delimiter=';')
                writer.writerow(['Дата', 'Индекс', 'Сделка', 'Пользователь', 'Поле', 'Было', 'Стало'])
                for r in history_qs:
                    writer.writerow([
                        r.changed_at.strftime('%d.%m.%Y %H:%M'),
                        r.deal.index, r.deal.title,
                        r.user.username if r.user else "Система",
                        r.field_name, r.old_value or "—", r.new_value or "—",
                    ])
                return response
            except Exception:
                log_path = os.path.join(settings.BASE_DIR, 'worklog_export_error.log')
                with open(log_path, 'a', encoding='utf-8') as f:
                    f.write(f"\n=== {time.time()} ===\n")
                    f.write(traceback.format_exc())
                raise

        return render(request, 'crm/work_log.html', {
            'active_tab': 'history',
            'history': history_qs[:300],
            'unique_fields': DealHistory.objects.values_list('field_name', flat=True).distinct(),
            'users': User.objects.filter(dealhistory__isnull=False).distinct(),
        })

    else:
        # Оптимизация запросов: подтягиваем связанные данные
        deals_qs = Deal.objects.select_related(
            'company', 'responsible', 'stage_ref'
        ).prefetch_related(
            'invoices', 'broker_invoices', 'declarations'  # <-- ДОБАВИЛИ declarations
        ).all().order_by('-created_at')

        # --- НОВЫЕ ФИЛЬТРЫ ---
        # 1. Поиск по индексу сделки
        search_index = request.GET.get('search_index')
        if search_index:
            deals_qs = deals_qs.filter(index__icontains=search_index)

        # 2. Поиск по компании (фирме) — игнорируем регистр и лишние пробелы
        search_company = request.GET.get('search_company')
        if search_company:
            search_company = search_company.strip()  # Убираем пробелы по краям
            deals_qs = deals_qs.filter(
                Q(company__name__iregex=search_company) |  # iregex игнорирует регистр
                Q(company__inn__icontains=search_company)
            )
        company_id = request.GET.get('company_id')
        if company_id:
            deals_qs = deals_qs.filter(company_id=company_id)

        # 3. Поиск по документу (декларации)
        search_declaration = request.GET.get('search_declaration')
        if search_declaration:
            deals_qs = deals_qs.filter(
                Q(declarations__index__icontains=search_declaration) |
                Q(dt_number__icontains=search_declaration)  # также ищем по номеру ДТ в сделке
            ).distinct()

        # 4. Поиск по счету
        search_invoice = request.GET.get('search_invoice')
        if search_invoice:
            deals_qs = deals_qs.filter(
                Q(invoice_number__icontains=search_invoice) |
                Q(invoices__invoice_number__icontains=search_invoice)
            ).distinct()

        # --- СУЩЕСТВУЮЩИЕ ФИЛЬТРЫ ---
        date_from = request.GET.get('date_from')
        if date_from: deals_qs = deals_qs.filter(created_at__date__gte=date_from)
        date_to = request.GET.get('date_to')
        if date_to: deals_qs = deals_qs.filter(created_at__date__lte=date_to)
        status = request.GET.get('status')
        if status == 'paid': deals_qs = deals_qs.filter(is_paid=True)
        elif status == 'unpaid': deals_qs = deals_qs.filter(is_paid=False)

        closing_status = request.GET.get('closing_status')
        if closing_status:
            deals_qs = deals_qs.filter(closing_status=closing_status)

        # Быстрый фильтр «только неоплаченные» для выбора сделок в общий счёт
        if request.GET.get('unpaid_only') == '1':
            deals_qs = deals_qs.filter(is_paid=False)

        # Массовое создание общего счёта из выбранных сделок журнала работ
        if request.method == 'POST' and request.POST.get('action') == 'create_combined_invoice':
            selected_ids = [int(x) for x in request.POST.getlist('deal_ids') if str(x).isdigit()]
            selected_deals = list(Deal.objects.filter(id__in=selected_ids).select_related('company'))
            if not selected_deals:
                flash_messages.error(request, 'Выберите хотя бы одну сделку для общего счёта.')
            else:
                companies = {d.company_id for d in selected_deals if d.company_id}
                if len(companies) > 1:
                    flash_messages.error(request, 'Для общего счёта выберите сделки одного клиента.')
                else:
                    params = [f'deals={did}' for did in selected_ids]
                    params.append(f'deal={selected_deals[0].id}')
                    return redirect(f"{reverse('invoice_registry_edit')}?{'&'.join(params)}")

        # --- ЭКСПОРТ ---
        if request.GET.get('export') == 'excel':
            try:
                response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
                response['Content-Disposition'] = 'attachment; filename="deals_summary.csv"'
                writer = csv.writer(response, delimiter=';')

                writer.writerow([
                    'Индекс', 'Название', 'Компания', 'ИНН',
                    'Тип работы', 'Этап', 'Сумма (₽)',
                    'Оплачено', 'Номер счёта', 'Дата оплаты', 'Ответственный',
                    'Документ (ДТ/Серт.)',
                    'Статус выпуска (код)',
                    'Сумма обеспечения (₽)',
                    'Срок предоставления док-в',
                    'Закупка: Стоимость (₽)',
                    'Маржа (₽)',
                    'Закупка: Документ №',
                    'Закупка: Дата док-та',
                    'Закупка: Поставщик'
                ])

                for d in deals_qs:
                    invoices_str = ", ".join([str(inv.invoice_number) for inv in d.all_broker_invoices]) if d.all_broker_invoices else "—"
                    purchases = d.purchases.all() if hasattr(d, 'purchases') else []
                    purchase_cost = sum([p.amount for p in purchases]) if purchases else 0
                    purchase_docs = ", ".join([str(p.invoice_number) for p in purchases if p.invoice_number]) if purchases else "—"
                    purchase_dates = ", ".join([p.invoice_date.strftime('%d.%m.%Y') for p in purchases if p.invoice_date]) if purchases else "—"
                    purchase_suppliers = ", ".join([p.supplier.name for p in purchases if p.supplier]) if purchases else "—"
                    status_display = d.get_result_code_display() if d.result_code else "—"
                    deadline_str = d.security_deadline.strftime('%d.%m.%Y') if d.security_deadline else "—"

                    writer.writerow([
                        d.index, d.title, d.company.name, d.company.inn or "—",
                        d.get_work_type_display(), d.stage_ref.name if d.stage_ref else "—",
                        str(d.amount).replace('.', ','),
                        "Да" if d.is_paid else "Нет",
                        invoices_str,
                        d.payment_date.strftime('%d.%m.%Y') if d.payment_date else "—",
                        d.responsible.get_full_name() if d.responsible and d.responsible.get_full_name() else (d.responsible.username if d.responsible else "—"),
                        d.dt_number or "—",
                        status_display,
                        str(d.security_amount).replace('.', ',') if d.security_amount else "—",
                        deadline_str,
                        str(purchase_cost).replace('.', ','),
                        str(d.margin).replace('.', ','),
                        purchase_docs,
                        purchase_dates,
                        purchase_suppliers
                    ])
                return response
            except Exception:
                log_path = os.path.join(settings.BASE_DIR, 'worklog_export_error.log')
                with open(log_path, 'a', encoding='utf-8') as f:
                    f.write(f"\n=== {time.time()} ===\n")
                    f.write(traceback.format_exc())
                raise

        total_sum = deals_qs.aggregate(Sum('amount'))['amount__sum'] or 0
        paid_sum = deals_qs.filter(is_paid=True).aggregate(Sum('amount'))['amount__sum'] or 0

        return render(request, 'crm/work_log.html', {
            'active_tab': 'summary',
            'deals': deals_qs[:500],
            'total_sum': total_sum,
            'paid_sum': paid_sum,
            'unpaid_sum': total_sum - paid_sum,
            'companies': Company.objects.filter(deals__isnull=False).distinct().order_by('name'),
        })


@login_required
def work_log(request):
    """Старый адрес журнала работ: перенесён в Реестр (вкладка «Журнал работ»)."""
    params = request.GET.copy()
    if params.get('tab') == 'history':
        params['tab'] = 'history'
    else:
        params['tab'] = 'summary'
    return redirect(f"{reverse('deal_registry')}?{params.urlencode()}")


# ============================================================
#  РЕЕСТР
# ============================================================
@login_required
def deal_registry(request):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied

    active_tab = request.GET.get('tab', 'summary')

    # Журнал работ (сводка и история изменений) теперь является частью Реестра
    if active_tab in ('summary', 'worklog', 'history'):
        return _render_work_log(request, 'history' if active_tab == 'history' else 'summary')

    if active_tab == 'links':
        links = DealLink.objects.select_related(
            'from_deal', 'from_deal__company', 'to_deal', 'to_deal__company', 'created_by'
        ).all()
        search = request.GET.get('search')
        if search:
            links = links.filter(
                Q(from_deal__index__icontains=search) | Q(from_deal__title__icontains=search) |
                Q(to_deal__index__icontains=search) | Q(to_deal__title__icontains=search) |
                Q(from_deal__company__name__icontains=search) | Q(to_deal__company__name__icontains=search) |
                Q(comment__icontains=search)
            )
        relation_type = request.GET.get('relation_type')
        if relation_type:
            links = links.filter(relation_type=relation_type)

        if request.GET.get('export') == 'excel':
            response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
            response['Content-Disposition'] = 'attachment; filename="deal_links.csv"'
            writer = csv.writer(response, delimiter=';')
            writer.writerow(['Сделка 1', 'Сделка 2', 'Тип связи', 'Комментарий', 'Кто связал', 'Дата'])
            for l in links:
                writer.writerow([
                    l.from_deal.index, l.to_deal.index, l.get_relation_type_display(),
                    l.comment or '—', l.created_by.username if l.created_by else '—',
                    l.created_at.strftime('%d.%m.%Y %H:%M'),
                ])
            return response

        return render(request, 'crm/deal_registry.html', {
            'active_tab': 'links',
            'links': links[:500],
            'relation_types': DealLink.RELATION_TYPE_CHOICES,
        })

    if active_tab == 'clients':
        companies = Company.objects.all().order_by('name')
        search = request.GET.get('search')
        if search:
            companies = companies.filter(Q(name__icontains=search) | Q(inn__icontains=search))
        
        # --- ЭКСПОРТ КЛИЕНТОВ ---
        if request.GET.get('export') == 'excel':
            response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
            response['Content-Disposition'] = 'attachment; filename="clients_registry.csv"'
            writer = csv.writer(response, delimiter=';')
            writer.writerow(['Название', 'ИНН', 'КПП', 'ОГРН', 'Телефон', 'Email', 'Адрес'])
            for c in companies:
                writer.writerow([
                    c.name, c.inn or "—", c.kpp or "—", c.ogrn or "—", 
                    c.phone or "—", c.email or "—", c.legal_address or "—"
                ])
            return response
        # -------------------------

        return render(request, 'crm/deal_registry.html', {
            'active_tab': 'clients',
            'companies': companies,
        })

    elif active_tab == 'contracts':
        contracts = BrokerContract.objects.select_related('broker', 'deal', 'company').all()
        search = request.GET.get('search')
        if search:
            contracts = contracts.filter(Q(contract_number__icontains=search) | Q(broker__name__icontains=search))
        
        broker_id = request.GET.get('broker')
        if broker_id:
            contracts = contracts.filter(broker_id=broker_id)
            
        company_id = request.GET.get('company')
        if company_id:
            contracts = contracts.filter(company_id=company_id)
            
        date_from = request.GET.get('date_from')
        if date_from:
            contracts = contracts.filter(contract_date__gte=date_from)
            
        date_to = request.GET.get('date_to')
        if date_to:
            contracts = contracts.filter(contract_date__lte=date_to)
        
        # --- ЭКСПОРТ ДОГОВОРОВ ---
        if request.GET.get('export') == 'excel':
            response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
            response['Content-Disposition'] = 'attachment; filename="contracts_registry.csv"'
            writer = csv.writer(response, delimiter=';')
            writer.writerow(['Брокер', 'Клиент', 'Номер', 'Дата', 'Сделка', 'Комментарий'])
            for c in contracts:
                writer.writerow([
                    c.broker.name, 
                    c.company.name if c.company else "—", 
                    c.contract_number, 
                    c.contract_date.strftime('%d.%m.%Y') if c.contract_date else "—", 
                    c.deal.index if c.deal else "—", 
                    c.comment or "—"
                ])
            return response
        # -------------------------

        return render(request, 'crm/deal_registry.html', {
            'active_tab': 'contracts',
            'contracts': contracts,
            'brokers': Broker.objects.all(),
            'companies': Company.objects.all(),
        })

    elif active_tab == 'invoices':
        invoices = BrokerInvoice.objects.select_related('broker', 'deal').all()
        search = request.GET.get('search')
        if search:
            invoices = invoices.filter(Q(invoice_number__icontains=search) | Q(broker__name__icontains=search))
        
        is_paid = request.GET.get('is_paid')
        if is_paid == '1': invoices = invoices.filter(is_paid=True)
        elif is_paid == '0': invoices = invoices.filter(is_paid=False)

        # --- ЭКСПОРТ СЧЕТОВ ---
        if request.GET.get('export') == 'excel':
            response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
            response['Content-Disposition'] = 'attachment; filename="invoices_registry.csv"'
            writer = csv.writer(response, delimiter=';')
            writer.writerow(['Номер', 'Брокер', 'Договор', 'Клиент', 'Дата', 'Сумма', 'Статус', 'Сделка'])
            for i in invoices:
                writer.writerow([
                    i.invoice_number, i.broker.name,
                    i.contract.contract_number if i.contract else "—",
                    i.company.name if i.company else "—",
                    i.invoice_date.strftime('%d.%m.%Y') if i.invoice_date else "—", 
                    i.amount, "Оплачен" if i.is_paid else "Не оплачен",
                    ", ".join(d.index for d in i.all_deals) if i.all_deals else "—"
                ])
            return response
        # -----------------------

        return render(request, 'crm/deal_registry.html', {
            'active_tab': 'invoices',
            'invoices': invoices,
        })

    elif active_tab == 'closing':
        docs = ClosingDocument.objects.select_related('company', 'deal').all()
        search = request.GET.get('search')
        if search:
            docs = docs.filter(Q(doc_number__icontains=search) | Q(company__name__icontains=search))
        
        doc_type = request.GET.get('doc_type')
        if doc_type: docs = docs.filter(doc_type=doc_type)

        # --- ЭКСПОРТ ЗАКРЫВАЮЩИХ ---
        if request.GET.get('export') == 'excel':
            response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
            response['Content-Disposition'] = 'attachment; filename="closing_docs_registry.csv"'
            writer = csv.writer(response, delimiter=';')
            writer.writerow(['Тип', 'Номер', 'Клиент', 'Дата', 'Сумма', 'Сделка'])
            for d in docs:
                writer.writerow([
                    d.get_doc_type_display(), d.doc_number, d.company.name, 
                    d.doc_date.strftime('%d.%m.%Y') if d.doc_date else "—", 
                    d.amount, d.deal.index if d.deal else "—"
                ])
            return response
        # ---------------------------

        return render(request, 'crm/deal_registry.html', {
            'active_tab': 'closing',
            'closing_docs': docs,
        })

    else:
        # СДЕЛКИ (По умолчанию)
        deals = Deal.objects.select_related('company', 'responsible', 'stage_ref').prefetch_related('invoices').all().order_by('-created_at')
        search = request.GET.get('search')
        if search:
            deals = deals.filter(Q(index__icontains=search) | Q(title__icontains=search) | Q(company__name__icontains=search) | Q(company__inn__icontains=search))
        company_id = request.GET.get('company')
        if company_id: deals = deals.filter(company_id=company_id)
        responsible_id = request.GET.get('responsible')
        if responsible_id: deals = deals.filter(responsible_id=responsible_id)
        is_paid = request.GET.get('is_paid')
        if is_paid == '1': deals = deals.filter(is_paid=True)
        elif is_paid == '0': deals = deals.filter(is_paid=False)

        if request.GET.get('export') == 'excel':
            response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
            response['Content-Disposition'] = 'attachment; filename="deals_registry.csv"'
            writer = csv.writer(response, delimiter=';')
            writer.writerow(['Индекс', 'Название', 'Компания', 'ИНН', 'Тип работы', 'Этап', 'Сумма (₽)', 'Оплачено', 'Номер счёта', 'Дата оплаты', 'Ответственный', 'Дата создания'])
            for d in deals:
                writer.writerow([d.index, d.title, d.company.name, d.company.inn or "—", d.get_work_type_display(), d.stage_ref.name if d.stage_ref else "—", d.amount, "Да" if d.is_paid else "Нет", d.invoice_number or "—", d.payment_date.strftime('%d.%m.%Y') if d.payment_date else "—", d.responsible.username if d.responsible else "—", d.created_at.strftime('%d.%m.%Y')])
            return response

        total_sum = deals.aggregate(Sum('amount'))['amount__sum'] or 0
        paid_sum = deals.filter(is_paid=True).aggregate(Sum('amount'))['amount__sum'] or 0
        unpaid_sum = total_sum - paid_sum

        return render(request, 'crm/deal_registry.html', {
            'active_tab': 'deals',
            'deals': deals[:500],
            'total_sum': total_sum,
            'paid_sum': paid_sum,
            'unpaid_sum': unpaid_sum,
            'companies': Company.objects.all().order_by('name'),
            'responsibles': User.objects.filter(deal__isnull=False).distinct().order_by('username'),
        })

# ============================================================
#  УПРАВЛЕНИЕ РЕЕСТРОМ
# ============================================================
@login_required
def contract_registry_edit(request, contract_id=None):
    if not (request.user.is_superuser or request.user.is_staff): 
        raise PermissionDenied
    
    contract = get_object_or_404(BrokerContract, id=contract_id) if contract_id else None

    if request.method == 'POST':
        form = BrokerContractForm(request.POST, request.FILES, instance=contract)
        if form.is_valid():
            saved_contract = form.save(commit=False)
            
            # Если клиент не выбран, но есть сделка — берем клиента из сделки
            if not saved_contract.company and saved_contract.deal:
                saved_contract.company = saved_contract.deal.company
                
            saved_contract.save()
            flash_messages.success(request, 'Договор сохранен.')
            return redirect(f"{reverse('deal_registry')}?tab=contracts")
    else:
        form = BrokerContractForm(instance=contract)

    return render(request, 'crm/registry_form.html', {
        'form': form, 
        'title': 'Договор с брокером', 
        'back_url': f"{reverse('deal_registry')}?tab=contracts"
    })

@login_required
def contract_registry_delete(request, contract_id):
    if not (request.user.is_superuser or request.user.is_staff): raise PermissionDenied
    get_object_or_404(BrokerContract, id=contract_id).delete()
    flash_messages.success(request, 'Запись удалена.')
    return redirect(f"{reverse('deal_registry')}?tab=contracts")


@login_required
def deal_link_edit(request, link_id=None, deal_id=None):
    """Добавление/редактирование связи между сделками."""
    link = get_object_or_404(DealLink, id=link_id) if link_id else None
    deal = get_object_or_404(Deal, id=deal_id) if deal_id else None

    if request.method == 'POST':
        form = DealLinkForm(request.POST, instance=link)
        if form.is_valid():
            obj = form.save(commit=False)
            if not obj.created_by_id:
                obj.created_by = request.user
            obj.save()
            flash_messages.success(request, 'Связь сделок сохранена.')
            if deal:
                return redirect('deal_detail', deal_id=deal.id)
            return redirect(f"{reverse('deal_registry')}?tab=links")
    else:
        initial = {}
        if deal and not link:
            initial['from_deal'] = deal
        form = DealLinkForm(instance=link, initial=initial)

    return render(request, 'crm/deal_link_form.html', {
        'form': form,
        'deal': deal,
        'title': 'Связь между сделками',
        'back_url': reverse('deal_detail', kwargs={'deal_id': deal.id}) if deal else f"{reverse('deal_registry')}?tab=links",
    })


@login_required
@require_POST
def deal_link_delete(request, link_id):
    link = get_object_or_404(DealLink, id=link_id)
    deal_id = request.POST.get('deal_id') or request.GET.get('deal')
    link.delete()
    flash_messages.success(request, 'Связь удалена.')
    if deal_id:
        return redirect('deal_detail', deal_id=deal_id)
    return redirect(f"{reverse('deal_registry')}?tab=links")



def _save_uploaded_message_files(files):
    """
    Сохраняет загруженные/вставленные/перетащенные файлы в MEDIA_ROOT/email_attachments.
    Уникальное имя на диске исключает перезапись при отправке нескольких скриншотов
    или файлов с одинаковым названием.
    """
    attach_dir = os.path.join(settings.MEDIA_ROOT, 'email_attachments')
    os.makedirs(attach_dir, exist_ok=True)
    result = []
    for f in files:
        if not f:
            continue
        name = re.sub(r'[^\w\.-]', '_', os.path.basename(f.name or 'file')) or 'file'
        unique_name = f"{uuid.uuid4().hex[:8]}_{name}"
        with open(os.path.join(attach_dir, unique_name), 'wb+') as dest:
            for chunk in f.chunks():
                dest.write(chunk)
        url = f"{settings.MEDIA_URL}email_attachments/{unique_name}"
        result.append({
            'name': name,
            'url': url,
            'content_uri': f"https://crm.e-10.ru{url}",
        })
    return result


def _normalize_attachments(raw):
    if not raw:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw:
        if isinstance(item, str):
            url = item
            name = url.rsplit('/', 1)[-1].split('?')[0] or 'file'
            item = {'name': name, 'url': url}
        if not isinstance(item, dict):
            continue
        url = item.get('url') or item.get('contentUri') or item.get('content_uri') or ''
        if not url:
            continue
        name = item.get('name') or item.get('filename') or url.rsplit('/', 1)[-1].split('?')[0] or 'file'
        out.append({'name': name, 'url': url, 'type': item.get('type') or ''})
    return out


def _wazzup_message_attachments(message_data):
    attachments = []
    content_uri = message_data.get('contentUri') or message_data.get('contentURI')
    if content_uri:
        name = message_data.get('fileName') or message_data.get('name') or content_uri.rsplit('/', 1)[-1].split('?')[0] or 'file'
        attachments.append({'name': name, 'url': content_uri, 'type': message_data.get('type') or ''})
    for key in ('attachments', 'files'):
        for item in (message_data.get(key) or []):
            if isinstance(item, str):
                item = {'url': item}
            if not isinstance(item, dict):
                continue
            url = item.get('url') or item.get('contentUri') or item.get('content_uri')
            if not url:
                continue
            attachments.append({
                'name': item.get('name') or item.get('fileName') or url.rsplit('/', 1)[-1].split('?')[0] or 'file',
                'url': url,
                'type': item.get('type') or message_data.get('type') or '',
            })
    seen = set()
    uniq = []
    for a in attachments:
        if a['url'] in seen:
            continue
        seen.add(a['url'])
        uniq.append(a)
    return uniq


def resolve_invoice_broker_and_contract(deal=None, company=None, broker_id=None, contract_id=None):
    """
    Подбирает договор с брокером и брокера для счёта.
    Приоритет договора: выбранный вручную -> по сделке -> по компании -> по брокеру.
    Если брокер не выбран, он подставляется из договора (затем из сделки).
    Возвращает (Broker|None, BrokerContract|None).
    """
    if not company and deal:
        company = deal.company

    broker_id = broker_id or None
    contract_id = contract_id or None
    broker = Broker.objects.filter(id=broker_id).first() if broker_id else None
    contract = (
        BrokerContract.objects.filter(id=contract_id).select_related('broker').first()
        if contract_id else None
    )

    if not contract:
        if deal:
            contract = (
                BrokerContract.objects.filter(deal=deal)
                .select_related('broker').order_by('-contract_date', '-id').first()
            )
        if not contract and company:
            contract = (
                BrokerContract.objects.filter(company=company)
                .select_related('broker').order_by('-contract_date', '-id').first()
            )

    # Если пользователь выбрал брокера вручную, договор должен быть этого брокера
    if broker and contract and contract.broker_id != broker.id:
        contract = (
            BrokerContract.objects.filter(broker=broker)
            .select_related('broker').order_by('-contract_date', '-id').first()
        )
    if not contract and broker:
        contract = (
            BrokerContract.objects.filter(broker=broker)
            .select_related('broker').order_by('-contract_date', '-id').first()
        )

    if contract and not broker:
        broker = contract.broker
    if not broker and deal and deal.broker_id:
        broker = deal.broker
        if not contract:
            contract = (
                BrokerContract.objects.filter(broker=broker)
                .select_related('broker').order_by('-contract_date', '-id').first()
            )
    return broker, contract


def next_broker_invoice_number(broker):
    """Следующий номер счёта для брокера в текущем году."""
    if not broker:
        return None
    last_invoice = BrokerInvoice.objects.filter(
        broker=broker, invoice_date__year=timezone.now().year
    ).order_by('-id').first()
    if last_invoice and last_invoice.invoice_number:
        nums = re.findall(r'\d+', last_invoice.invoice_number)
        if nums:
            return str(int(nums[-1]) + 1)
    return "1"


def _parse_deal_ids(raw_values):
    ids = []
    for raw in raw_values:
        if raw is None:
            continue
        for part in str(raw).replace(';', ',').split(','):
            part = part.strip()
            if part.isdigit():
                val = int(part)
                if val not in ids:
                    ids.append(val)
    return ids


def _collect_invoice_deals(request, form=None, saved_invoice=None):
    """Собирает сделки для счёта из формы/URL/существующего счёта."""
    deal_ids = []
    if request.method == 'POST':
        deal_ids.extend(_parse_deal_ids(request.POST.getlist('deals')))
    else:
        deal_ids.extend(_parse_deal_ids(request.GET.getlist('deals')))
        deal_ids.extend(_parse_deal_ids([request.GET.get('deal_ids', '')]))
        deal_ids.extend(_parse_deal_ids([request.GET.get('deal', '')]))

    if form and form.is_valid():
        deal_ids.extend([d.id for d in form.cleaned_data.get('deals', [])])
        if form.cleaned_data.get('deal'):
            deal_ids.append(form.cleaned_data['deal'].id)
    elif saved_invoice:
        deal_ids.extend(saved_invoice.all_deal_ids)

    unique = []
    for did in deal_ids:
        if did not in unique:
            unique.append(did)
    deals = list(Deal.objects.filter(id__in=unique).select_related('company', 'broker'))
    deals.sort(key=lambda d: unique.index(d.id))
    return deals


@login_required
def invoice_registry_edit(request, invoice_id=None):
    if not (request.user.is_superuser or request.user.is_staff): 
        raise PermissionDenied
    
    invoice = get_object_or_404(BrokerInvoice, id=invoice_id) if invoice_id else None
    selected_deals = _collect_invoice_deals(request, saved_invoice=invoice)

    if request.method == 'POST':
        form = BrokerInvoiceForm(request.POST, request.FILES, instance=invoice)
        if form.is_valid():
            selected_deals = _collect_invoice_deals(request, form=form, saved_invoice=invoice)
            saved_invoice = form.save(commit=False)
            
            if not saved_invoice.deal and selected_deals:
                saved_invoice.deal = selected_deals[0]

            # Автозаполнение компании из выбранных сделок, если не указана
            if not saved_invoice.company:
                for d in selected_deals:
                    if d.company_id:
                        saved_invoice.company = d.company
                        break

            primary_deal = saved_invoice.deal or (selected_deals[0] if selected_deals else None)

            # Автоподстановка договора и брокера (если не выбраны вручную)
            saved_invoice.broker, saved_invoice.contract = resolve_invoice_broker_and_contract(
                deal=primary_deal,
                company=saved_invoice.company,
                broker_id=saved_invoice.broker_id,
                contract_id=saved_invoice.contract_id,
            )
            if not saved_invoice.broker:
                form.add_error('broker', 'Не удалось определить брокера. Выберите брокера или договор с брокером.')
                return render(request, 'crm/registry_form.html', {
                    'form': form,
                    'title': 'Счёт брокера',
                    'back_url': f"{reverse('deal_registry')}?tab=invoices",
                    'selected_deals': selected_deals,
                })
            if not saved_invoice.invoice_number:
                saved_invoice.invoice_number = next_broker_invoice_number(saved_invoice.broker) or "1"

            # Для общего счёта: если сумма не задана/нулевая и выбрано несколько сделок — берём сумму сделок
            if (not saved_invoice.amount or saved_invoice.amount == 0) and len(selected_deals) > 1:
                saved_invoice.amount = sum((d.amount or 0) for d in selected_deals)
            
            saved_invoice.save()
            form.save_m2m()
            if selected_deals:
                saved_invoice.deals.set(selected_deals)
            saved_invoice.sync_deals()
            
            flash_messages.success(request, 'Счёт сохранен.')
            
            if saved_invoice.deal:
                return redirect('deal_detail', deal_id=saved_invoice.deal.id)
            return redirect(f"{reverse('deal_registry')}?tab=invoices")
    else:
        initial_data = {}
        if not invoice:
            deal_id = request.GET.get('deal')
            broker_id = request.GET.get('broker')
            contract_id = request.GET.get('contract')

            deal = selected_deals[0] if selected_deals else (Deal.objects.filter(id=deal_id).first() if deal_id else None)
            if deal and deal not in selected_deals:
                selected_deals = [deal] + selected_deals

            if deal:
                initial_data['deal'] = deal
                initial_data['company'] = deal.company
            if selected_deals:
                initial_data['deals'] = [d.id for d in selected_deals]
                initial_data['amount'] = sum((d.amount or 0) for d in selected_deals)
                companies = {d.company_id for d in selected_deals if d.company_id}
                if len(companies) == 1:
                    initial_data['company'] = selected_deals[0].company

            broker, contract = resolve_invoice_broker_and_contract(
                deal=deal,
                company=deal.company if deal else None,
                broker_id=broker_id,
                contract_id=contract_id,
            )
            if broker:
                initial_data['broker'] = broker
                initial_data['invoice_number'] = next_broker_invoice_number(broker)
            if contract:
                initial_data['contract'] = contract

            initial_data['invoice_date'] = timezone.now().strftime('%Y-%m-%d')
            
        form = BrokerInvoiceForm(instance=invoice, initial=initial_data)
        if invoice:
            selected_deals = invoice.all_deals

    return render(request, 'crm/registry_form.html', {
        'form': form, 
        'title': 'Счёт брокера', 
        'back_url': f"{reverse('deal_registry')}?tab=invoices",
        'selected_deals': selected_deals,
    })

# ============================================================
#  ПЕЧАТЬ СЧЁТА
# ============================================================

@login_required
def print_invoice(request, invoice_id):
    invoice = get_object_or_404(BrokerInvoice, id=invoice_id)
    
    # Формируем строку по стандарту ГОСТ Р 56042-2014
    # Name - получатель, PersonalAcc - расчетный счет, BankName - банк, BIC - БИК, CorrespAcc - корсчет
    # Sum - сумма в копейках (умножаем на 100 и переводим в целое число)
    
    amount_kopecks = int(invoice.amount * 100)
    
    # Получатель по договору (если в модели предусмотрено поле recipient) — для QR/печати
    recipient_for_qr = invoice.broker
    if invoice.contract and getattr(invoice.contract, 'recipient', None):
        recipient_for_qr = invoice.contract.recipient
    else:
        deal_for_contract = invoice.deal or invoice.deals.first()
        contract_for_recipient = None
        if deal_for_contract and invoice.company_id:
            contract_for_recipient = BrokerContract.objects.filter(
                company=invoice.company, deal=deal_for_contract
            ).first()
        if not contract_for_recipient and invoice.company_id:
            contract_for_recipient = BrokerContract.objects.filter(
                company=invoice.company, deal__isnull=True
            ).order_by('-contract_date').first()
        if contract_for_recipient and getattr(contract_for_recipient, 'recipient', None):
            recipient_for_qr = contract_for_recipient.recipient

    # Очищаем строки от лишних символов, чтобы не ломать QR
    recipient_name = (recipient_for_qr.name or "").replace('"', '') if recipient_for_qr else ""
    
    qr_text = (
        f"ST00012|"
        f"Name={recipient_name}|"
        f"PersonalAcc={recipient_for_qr.bank_account or ''}|"
        f"BankName={recipient_for_qr.bank_name or ''}|"
        f"BIC={recipient_for_qr.bank_bik or ''}|"
        f"CorrespAcc={recipient_for_qr.bank_corr or ''}|"
        f"Sum={amount_kopecks}|"
        f"Purpose=Оплата по счету №{invoice.invoice_number} от {invoice.invoice_date.strftime('%d.%m.%Y')}|"
        f"PayeeINN={recipient_for_qr.inn or ''}"
    )
    
    # Генерируем QR-код
    qr = qrcode.QRCode(version=10, box_size=10, border=2) # Увеличили version для длинной строки
    qr.add_data(qr_text)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    qr_base64 = base64.b64encode(buffer.getvalue()).decode()

    invoice_deals = invoice.all_deals
    primary_deal = invoice.deal or (invoice_deals[0] if invoice_deals else None)

    # Ищем договор: выбранный в счёте -> по сделке -> общий по компании
    contract = invoice.contract
    if not contract and primary_deal:
        contract = BrokerContract.objects.filter(company=invoice.company, deal=primary_deal).first()
    if not contract and invoice.company_id:
        contract = BrokerContract.objects.filter(company=invoice.company, deal__isnull=True).order_by('-contract_date').first()

    # Подстановка получателя: из договора счёта/найденного договора, иначе сам брокер
    recipient = invoice.broker
    if invoice.contract and getattr(invoice.contract, 'recipient', None):
        recipient = invoice.contract.recipient
    elif contract and getattr(contract, 'recipient', None):
        recipient = contract.recipient

    context = {
        'invoice': invoice,
        'contract': contract,
        'qr_code': qr_base64,
        'recipient': recipient,
        'invoice_deals': invoice_deals,
        'primary_deal': primary_deal,
    }
    return render(request, 'crm/print_invoice.html', context)

@login_required
def closing_doc_registry_edit(request, doc_id=None):
    if not (request.user.is_superuser or request.user.is_staff): raise PermissionDenied
    doc = get_object_or_404(ClosingDocument, id=doc_id) if doc_id else None

    if request.method == 'POST':
        form = ClosingDocumentForm(request.POST, request.FILES, instance=doc)
        if form.is_valid():
            form.save()
            flash_messages.success(request, 'Документ сохранен.')
            return redirect(f"{reverse('deal_registry')}?tab=closing")
    else:
        form = ClosingDocumentForm(instance=doc)

    return render(request, 'crm/registry_form.html', {
        'form': form, 
        'title': 'Закрывающий документ', 
        'back_url': f"{reverse('deal_registry')}?tab=closing"
    })


# ============================================================
#  СКЛОНЕНИЕ ФИО (petrovich любой версии + словарь исключений)
# ============================================================
try:
    import petrovich
    PETROVICH_AVAILABLE = True
except ImportError:
    PETROVICH_AVAILABLE = False
    print("⚠️ petrovich не установлен. Склонение ФИО будет только через словарь.")

# Словарь исключений — гарантирует 100% точность для "сложных" ФИО
DIRECTOR_DECLENSIONS = {
    "Широбокова Анна Ивановна": {
        "genitive": "Широбоковой Анны Ивановны",
        "dative": "Широбоковой Анне Ивановне",
        "instrumental": "Широбоковой Анной Ивановной",
    },
    "Авдеенко Александр Валериевич": {
        "genitive": "Авдеенко Александра Валериевича",
        "dative": "Авдеенко Александру Валериевичу",
        "instrumental": "Авдеенко Александром Валериевичем",
    },
    "Широбоков Антон Сергеевич": {
        "genitive": "Широбокова Антона Сергеевича",
        "dative": "Широбокову Антону Сергеевичу",
        "instrumental": "Широбоковым Антоном Сергеевичем",
    },
}

# Маппинг наших падежей в падежи petrovich
PETROVICH_CASE_MAP = {
    "genitive": "genitive",          # кого?
    "dative": "dative",              # кому?
    "instrumental": "instrumental",  # кем?
}


def _petrovich_decline(full_name: str, case: str) -> str:
    """
    Склоняет ФИО через petrovich.
    Работает и со старой (0.x), и с новой (1.x) версией библиотеки.
    """
    parts = full_name.strip().split()
    if len(parts) < 2:
        return full_name  # только фамилия — не трогаем

    lastname = parts[0]
    firstname = parts[1]
    middlename = parts[2] if len(parts) > 2 else None

    petro_case = PETROVICH_CASE_MAP.get(case, "genitive")

    # --- ВАРИАНТ 1: Новая версия petrovich (1.x) ---
    if hasattr(petrovich, "firstname"):
        try:
            result_last = petrovich.lastname(lastname, petro_case)
            result_first = petrovich.firstname(firstname, petro_case)
            result_mid = petrovich.middlename(middlename, petro_case) if middlename else None
            result = f"{result_last} {result_first}"
            if result_mid:
                result += f" {result_mid}"
            return result
        except Exception:
            pass

    # --- ВАРИАНТ 2: Старая версия petrovich (0.x) ---
    if hasattr(petrovich, "male") and hasattr(petrovich, "female"):
        try:
            gender = "male"
            if middlename:
                m = middlename.lower()
                if m.endswith(("овна", "евна", "ична", "инична")):
                    gender = "female"

            petro = petrovich.male if gender == "male" else petrovich.female
            result_last = petro.lastname(lastname, petro_case)
            result_first = petro.firstname(firstname, petro_case)
            result_mid = petro.middlename(middlename, petro_case) if middlename else None
            result = f"{result_last} {result_first}"
            if result_mid:
                result += f" {result_mid}"
            return result
        except Exception:
            pass

    return full_name


def decline_fio(full_name: str, case: str = "genitive") -> str:
    """
    Универсальная функция склонения ФИО.
    Приоритет:
    1. Словарь исключений (100% точность).
    2. Библиотека petrovich (автоопределение пола и падежей).
    3. Фолбэк — ФИО как есть.
    """
    if not full_name or full_name.strip() in ("", "—"):
        return "—"

    clean_name = full_name.strip()

    # 1. Словарь
    if clean_name in DIRECTOR_DECLENSIONS:
        declensions = DIRECTOR_DECLENSIONS[clean_name]
        if case in declensions:
            return declensions[case]

    # 2. Petrovich
    if PETROVICH_AVAILABLE:
        try:
            return _petrovich_decline(clean_name, case)
        except Exception as e:
            print(f"⚠️ Ошибка склонения ФИО '{clean_name}': {e}")

    # 3. Фолбэк
    return clean_name


# ============================================================
#  ГЕНЕРАЦИЯ ДОГОВОРА
# ============================================================

@login_required
def contract_generate(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    if not request.user.is_superuser and deal.responsible != request.user:
        return redirect('dashboard')

    if request.method == 'POST':
        broker_id = request.POST.get('broker')
        broker = get_object_or_404(Broker, id=broker_id) if broker_id else deal.broker

        if not broker:
            flash_messages.error(request, 'Выберите брокера для создания договора.')
            return redirect('contract_generate', deal_id=deal.id)

        contract_date_str = request.POST.get('contract_date')
        try:
            contract_date = datetime.datetime.strptime(contract_date_str, '%Y-%m-%d').date() if contract_date_str else timezone.now().date()
        except ValueError:
            contract_date = timezone.now().date()

        # --- Дата окончания договора (31 декабря следующего года) ---
        contract_end_date = datetime.date(contract_date.year + 1, 12, 31)

        prefix = request.POST.get('contract_prefix', 'ЭД').strip().upper()

        existing_contracts = BrokerContract.objects.filter(
            broker=broker,
            contract_number__endswith=f"-{prefix}"
        )

        max_num = 0
        for c in existing_contracts:
            num_part = c.contract_number.split('-')[0].strip()
            if num_part.isdigit():
                max_num = max(max_num, int(num_part))

        new_number = f"{max_num + 1}-{prefix}"

        template_name = 'contract_ip.docx' if broker.broker_type == 'IP' else 'contract_le.docx'
        template_path = os.path.join(settings.MEDIA_ROOT, 'templates_docx', template_name)

        if not os.path.exists(template_path):
            flash_messages.error(request, f'ОШИБКА: Шаблон {template_name} не найден в папке media/templates_docx/')
            return redirect('contract_generate', deal_id=deal.id)

        doc = DocxDocument(template_path)

        date_str = f"{contract_date.day} {MONTH_NAMES_GENITIVE[contract_date.month]} {contract_date.year} г."

        company = deal.company

        # --- Склонение ФИО директора БРОКЕРА ---
        broker_director_name = broker.director or ""
        broker_director_genitive = decline_fio(broker_director_name, case="genitive")
        broker_director_dative = decline_fio(broker_director_name, case="dative")
        broker_director_instrumental = decline_fio(broker_director_name, case="instrumental")

        # --- Склонение ФИО директора КЛИЕНТА (со стороны компании) ---
        client_director_name = company.authorized_person or ""
        client_director_genitive = decline_fio(client_director_name, case="genitive")
        client_director_dative = decline_fio(client_director_name, case="dative")
        client_director_instrumental = decline_fio(client_director_name, case="instrumental")

        replacements = {
            '{{ contract_number }}': new_number,
            '{{ contract_date }}': date_str,
            '{{ contract_end_date }}': f"31 декабря {contract_end_date.year} года",

            # --- КОМПАНИЯ (Клиент) ---
            '{{ company_name }}': company.name or '—',
            '{{ company_short_name }}': company.short_name or company.name or '—',
            '{{ company_inn }}': company.inn or '—',
            '{{ company_kpp }}': company.kpp or '—',
            '{{ company_ogrn }}': company.ogrn or '—',
            '{{ company_edo }}': company.edo or '—',
            '{{ company_email }}': company.email or '—',
            '{{ company_phone }}': company.phone or '—',
            '{{ company_address }}': company.legal_address or '—',
            '{{ company_authorized }}': company.authorized_person or '—',
            '{{ company_authorized_initials }}': company.authorized_person_initials or '—',
            '{{ company_authorized_position }}': company.authorized_position or '—',
            '{{ company_bank_name }}': company.bank_name or '—',
            '{{ company_bank_account }}': company.bank_account or '—',
            '{{ company_bank_corr }}': company.bank_corr or '—',
            '{{ company_bank_bik }}': company.bank_bik or '—',

            # --- ДИРЕКТОР КЛИЕНТА (склонения) ---
            '{{ client_director }}': company.authorized_person or '—',
            '{{ client_director_genitive }}': client_director_genitive,
            '{{ client_director_dative }}': client_director_dative,
            '{{ client_director_instrumental }}': client_director_instrumental,

            # --- БРОКЕР (Исполнитель) ---
            '{{ broker_name }}': broker.name,
            '{{ broker_short_name }}': getattr(broker, 'short_name', '') or broker.name,
            '{{ broker_inn }}': broker.inn or '—',
            '{{ broker_kpp }}': broker.kpp or '—',
            '{{ broker_ogrn }}': broker.ogrn or '—',
            '{{ broker_address }}': broker.address or '—',
            '{{ broker_phone }}': broker.phone or '—',
            '{{ broker_email }}': broker.email or '—',
            '{{ broker_edo }}': broker.edo or '—',
            '{{ broker_bank_name }}': broker.bank_name or '—',
            '{{ broker_bank_account }}': broker.bank_account or '—',
            '{{ broker_bank_corr }}': broker.bank_corr or '—',
            '{{ broker_bank_bik }}': broker.bank_bik or '—',

            # --- ДИРЕКТОР БРОКЕРА (склонения) ---
            '{{ broker_director }}': broker.director or '—',
            '{{ broker_director_genitive }}': broker_director_genitive,
            '{{ broker_director_dative }}': broker_director_dative,
            '{{ broker_director_instrumental }}': broker_director_instrumental,

            '{{ deal_amount }}': f"{deal.amount:,.2f} ₽",
            '{{ work_type }}': deal.get_work_type_display(),
        }

        def replace_text_in_doc(document, key, value):
            # 1. Обработка обычных абзацев
            for p in document.paragraphs:
                if key in p.text:
                    # Объединяем весь текст абзаца, делаем замену и собираем обратно
                    inline = p.runs
                    for i in range(len(inline)):
                        if key in inline[i].text:
                            # Если ключ целиком в одном run - просто меняем
                            inline[i].text = inline[i].text.replace(key, str(value))
                        else:
                            # Если ключ разорван - делаем "трюк" с объединением
                            # (упрощенная версия, работает в 95% случаев)
                            full_text = "".join([r.text for r in inline])
                            if key in full_text:
                                full_text = full_text.replace(key, str(value))
                                # Очищаем все run-ы и записываем всё в первый
                                inline[0].text = full_text
                                for r in inline[1:]:
                                    r.text = ""
                                break

            # 2. Обработка таблиц
            for table in document.tables:
                for row in table.rows:
                    for cell in row.cells:
                        for p in cell.paragraphs:
                            inline = p.runs
                            full_text = "".join([r.text for r in inline])
                            if key in full_text:
                                full_text = full_text.replace(key, str(value))
                                inline[0].text = full_text
                                for r in inline[1:]:
                                    r.text = ""

            # 3. Обработка колонтитулов (headers/footers)
            for section in document.sections:
                for header in [section.header, section.footer]:
                    for p in header.paragraphs:
                        inline = p.runs
                        full_text = "".join([r.text for r in inline])
                        if key in full_text:
                            full_text = full_text.replace(key, str(value))
                            inline[0].text = full_text
                            for r in inline[1:]:
                                r.text = ""

        for key, val in replacements.items():
            replace_text_in_doc(doc, key, val)

        save_dir = os.path.join(settings.MEDIA_ROOT, 'contracts', broker.name)
        os.makedirs(save_dir, exist_ok=True)
        filename = f"Договор_№{new_number}_{contract_date.strftime('%d%m%Y')}.docx"
        filepath = os.path.join(save_dir, filename)
        doc.save(filepath)

        deal.broker = broker
        deal.contract_number = new_number
        deal.contract_date = contract_date
        deal.save()

        BrokerContract.objects.create(
            broker=broker,
            contract_number=new_number,
            contract_date=contract_date,
            deal=deal,
            created_by=request.user,
            file=f"contracts/{broker.name}/{filename}"
        )

        Document.objects.create(
            deal=deal,
            file=f"contracts/{broker.name}/{filename}",
            doc_type="Договор с брокером",
            uploaded_by=request.user
        )

        flash_messages.success(request, f'Договор №{new_number} успешно сгенерирован и сохранен!')
        return redirect('deal_detail', deal_id=deal.id)

    return render(request, 'crm/contract_form.html', {
        'deal': deal,
        'brokers': Broker.objects.all(),
    })


@login_required
def print_choose(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    if not request.user.is_superuser and deal.responsible != request.user:
        return redirect('dashboard')
    
    generated_contracts = BrokerContract.objects.filter(deal=deal)
    generated_docs = deal.documents.all()

    return render(request, 'crm/print_choose.html', {
        'deal': deal,
        'generated_contracts': generated_contracts,
        'generated_docs': generated_docs,
    })


@login_required
def print_generate(request, deal_id, doc_type):
    deal = get_object_or_404(Deal, id=deal_id)

    if doc_type == 'invoice':
        buffer = generate_invoice_pdf(deal)
        filename = f"Инвойс_{deal.index}.pdf"
    elif doc_type == 'contract':
        buffer = generate_contract_pdf(deal)
        filename = f"Договор_{deal.contract_number or deal.index}.pdf"
    else:
        return redirect('deal_detail', deal_id=deal.id)

    response = HttpResponse(buffer.read(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# ============================================================
#  МЕССЕНДЖЕРЫ
# ============================================================
@login_required
@module_required('messaging', "Модуль отключён")
def messages_inbox(request):
    # --- АВТОМАТИЧЕСКАЯ ЗАГРУЗКА ПИСЕМ ---
    from messaging.models import Channel
    email_channels = Channel.objects.filter(channel_type='email', is_active=True)
    
    for channel in email_channels:
        # Проверяем, настроен ли IMAP
        if channel.imap_server and channel.email_login and channel.email_password:
            try:
                # Вызываем логику загрузки (можно вынести в отдельную функцию)
                # Но для простоты просто имитируем вызов через requests или напрямую
                # Лучше вынести логику из fetch_emails в отдельную функцию.
                pass 
            except Exception as e:
                print(f"Ошибка загрузки почты для {channel.name}: {e}")
    # -------------------------------------

    quick_filter = normalize_quick_filter(request.GET.get('filter'))
    all_messages = Message.objects.select_related('channel', 'contact').annotate(
        has_reply=Exists(reply_exists_subquery())
    ).order_by('-created_at')
    channel_type = request.GET.get('channel')
    if channel_type:
        all_messages = all_messages.filter(channel__channel_type=channel_type)

    chats = {}
    for msg in all_messages:
        chat_key = msg.external_chat_id or (msg.sender if msg.direction == 'in' else msg.recipient)
        if not chat_key:
            continue
        key = f"{msg.channel_id}_{chat_key}"
        if key not in chats:
            chat_name = msg.sender if msg.direction == 'in' else msg.recipient

            # Берём contact у текущего (последнего) сообщения;
            # если у него contact=None — ищем среди других сообщений этого чата
            contact = msg.contact
            if not contact:
                alt = (
                    Message.objects
                    .filter(
                        channel_id=msg.channel_id,
                        external_chat_id=chat_key,
                        contact__isnull=False,
                    )
                    .select_related('contact')
                    .order_by('-created_at')
                    .first()
                )
                if alt:
                    contact = alt.contact

            chats[key] = {
                'channel_id': msg.channel_id,
                'chat_id': chat_key,
                'name': (contact.full_name if contact and contact.full_name else chat_name) or "Без имени",
                'avatar_url': contact.avatar_url if contact else None,
                'channel_name': msg.channel.get_channel_type_display(),
                'channel_type': msg.channel.channel_type,
                'last_message': (msg.text or '')[:60] + ('...' if len(msg.text or '') > 60 else ''),
                'timestamp': msg.created_at,
                'new_count': 0,
                'unanswered_count': 0,
                'unassigned_count': 0,
            }

        if msg.direction == 'in' and not msg.is_rejected:
            if not msg.is_read:
                chats[key]['new_count'] += 1
            if msg.deal_id is None:
                chats[key]['unassigned_count'] += 1
            if not msg.has_reply and not msg.no_reply_needed:
                chats[key]['unanswered_count'] += 1

    chat_list = list(chats.values())
    if quick_filter == 'new':
        chat_list = [c for c in chat_list if c['new_count']]
    elif quick_filter == 'unanswered':
        chat_list = [c for c in chat_list if c['unanswered_count']]
    elif quick_filter == 'unassigned':
        chat_list = [c for c in chat_list if c['unassigned_count']]
    chat_list.sort(key=lambda x: x['timestamp'], reverse=True)
    return render(request, 'crm/messages_inbox.html', {
        'chats': chat_list,
        'channels': Channel.objects.filter(is_active=True),
        'quick_filter': quick_filter,
        'filter_counts': message_counts(),
        'filter_urls': quick_filter_urls(request),
        'active_channel_type': channel_type or '',
    })


@login_required
def get_chat_history(request):
    channel_id = request.GET.get('channel_id')
    chat_id = request.GET.get('chat_id')
    q = (request.GET.get('q') or '').strip()
    if not channel_id or not chat_id:
        return JsonResponse({'status': 'error', 'message': 'Не переданы параметры'}, status=400)

    if not q:
        Message.objects.filter(
            channel_id=channel_id, external_chat_id=chat_id,
            direction='in', is_read=False,
        ).update(is_read=True)

    messages = Message.objects.filter(
        channel_id=channel_id, external_chat_id=chat_id
    ).annotate(has_reply=Exists(reply_exists_subquery())).order_by('created_at')
    if not messages.exists():
        messages = Message.objects.filter(
            channel_id=channel_id
        ).filter(Q(sender=chat_id) | Q(recipient=chat_id)).annotate(
            has_reply=Exists(reply_exists_subquery())
        ).order_by('created_at')

    # Активные сделки чата + сообщение для создания сделки
    chat_messages = list(messages)
    deal_ids = list(dict.fromkeys(
        m.deal_id for m in chat_messages if m.deal_id
    ))
    deals_qs = Deal.objects.filter(id__in=deal_ids, closing_status='open').select_related('company')
    # Если сделки не привязаны напрямую, пробуем по контакту/компании
    if not deals_qs.exists():
        company_id = None
        last_contact_msg = next((m for m in reversed(chat_messages) if m.contact_id), None)
        if last_contact_msg and last_contact_msg.contact.company_id:
            company_id = last_contact_msg.contact.company_id
        else:
            last_in = next((m for m in reversed(chat_messages) if m.direction == 'in'), None)
            contact = find_company_contact(
                chat_id=chat_id,
                name=(last_in.sender or '') if last_in else '',
            )
            if contact and contact.company_id:
                company_id = contact.company_id
        if company_id:
            deals_qs = Deal.objects.filter(company_id=company_id, closing_status='open').select_related('company')
    deals = [{
        'id': d.id,
        'index': d.index,
        'title': d.title,
        'company': d.company.name if d.company else '',
        'url': reverse('deal_detail', args=[d.id]),
    } for d in deals_qs.order_by('-created_at')]

    last_in = next((m for m in reversed(chat_messages) if m.direction == 'in'), None)
    create_deal_url = reverse('create_deal_from_message', args=[last_in.id]) if last_in else reverse('deal_create')

    if q:
        q_lower = q.lower()
        filtered = []
        for m in chat_messages:
            text_match = (q_lower in ((m.clean_text or '').lower())
                          or q_lower in ((m.sender or '').lower())
                          or q_lower in ((m.transcription or '').lower()))
            attach_match = any(
                q_lower in ' '.join(str(a.get(k) or '') for k in ('name', 'type', 'url')).lower()
                for a in _normalize_attachments(m.attachments)
            )
            if text_match or attach_match:
                filtered.append(m)
        messages = filtered
    else:
        messages = chat_messages

    data = [{
        'id': m.id,
        'direction': m.direction,
        'text': m.clean_text,
        'transcription': m.transcription or '',
        'transcription_error': m.transcription_error or '',
        'sender': m.sender,
        'recipient': m.recipient,
        'author_name': (
            m.author.get_full_name() if m.author
            else (m.sender if m.direction == 'out' and m.sender and m.sender != 'CRM' else 'CRM')
        ),
        'created_at': m.created_at.strftime('%d.%m.%Y %H:%M'),
        'attachments': _normalize_attachments(m.attachments),
        'chat_type': m.chat_type or '',
        'chat_id': m.external_chat_id or '',
        'has_reply': bool(getattr(m, 'has_reply', False)),
        'no_reply_needed': m.no_reply_needed,
    } for m in messages]
    return JsonResponse({
        'status': 'success', 'messages': data, 'query': q,
        'deals': deals, 'create_deal_url': create_deal_url,
    })


@login_required
@require_POST
def transcribe_message(request, message_id):
    """Расшифровка голосового сообщения по запросу (результат кешируется в Message)."""
    from .services_transcription import find_audio_attachment, transcribe_audio_url

    msg = get_object_or_404(Message, pk=message_id)
    if msg.transcription:
        return JsonResponse({'status': 'success', 'text': msg.transcription, 'cached': True})

    attachments = _normalize_attachments(msg.attachments)
    audio = find_audio_attachment(attachments, preferred_url=(request.POST.get('attachment_url') or '').strip())
    if not audio:
        return JsonResponse({'status': 'error', 'message': 'В сообщении нет аудиовложения'}, status=400)

    result = transcribe_audio_url(audio['url'], audio.get('name') or '')
    if not result['success']:
        msg.transcription_error = (result.get('error') or 'Ошибка распознавания')[:255]
        msg.save(update_fields=['transcription_error'])
        return JsonResponse({'status': 'error', 'message': result['error']}, status=502)

    msg.transcription = result['text']
    msg.transcription_error = ''
    msg.save(update_fields=['transcription', 'transcription_error'])
    return JsonResponse({'status': 'success', 'text': msg.transcription})


@login_required
@require_POST
def toggle_no_reply_needed(request, message_id):
    """Отметить входящее сообщение как «не требует ответа» (или отменить отметку)."""
    msg = get_object_or_404(Message, pk=message_id)
    msg.no_reply_needed = not msg.no_reply_needed
    msg.save(update_fields=['no_reply_needed'])
    return JsonResponse({
        'status': 'success',
        'id': msg.id,
        'no_reply_needed': msg.no_reply_needed,
        'unanswered_count': message_counts()['unanswered_count'],
    })


@login_required
@require_POST
def bulk_no_reply_needed(request):
    """Массово отметить или снять отметку «не требует ответа»."""
    try:
        data = json.loads(request.body or b'{}')
    except (json.JSONDecodeError, TypeError):
        data = request.POST

    action = (data.get('action') or 'mark').strip()
    if action not in ('mark', 'unmark'):
        return JsonResponse({'status': 'error', 'message': 'Неизвестное действие'}, status=400)

    if action == 'mark':
        qs = unanswered_messages_qs()
    else:
        qs = incoming_messages_qs().filter(no_reply_needed=True)

    channel_id = data.get('channel_id')
    chat_id = data.get('chat_id')
    message_ids = data.get('message_ids')
    if channel_id:
        qs = qs.filter(channel_id=channel_id)
    if chat_id:
        qs = qs.filter(external_chat_id=chat_id)
    if message_ids:
        qs = qs.filter(id__in=message_ids)

    updated = qs.update(no_reply_needed=(action == 'mark'))
    counts = message_counts()
    return JsonResponse({
        'status': 'success',
        'updated': updated,
        'unanswered_count': counts['unanswered_count'],
        'no_reply_needed_count': counts['no_reply_needed_count'],
    })


@csrf_exempt
def telegram_webhook(request, channel_id):
    if request.method != 'POST':
        return JsonResponse({'ok': False}, status=405)
    channel = get_object_or_404(Channel, id=channel_id, channel_type='telegram')
    
    try:
        update = json.loads(request.body)
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    msg = update.get('message') or update.get('edited_message')
    if not msg:
        return JsonResponse({'ok': True})

    text = msg.get('text', '')
    from_user = msg.get('from', {})
    sender_name = f"{from_user.get('first_name', '')} {from_user.get('last_name', '')}".strip()
    chat_id = str(msg.get('chat', {}).get('id'))
    external_id = str(msg.get('message_id'))
    contact = find_company_contact(
        chat_id=chat_id,
        username=from_user.get('username', ''),
        name=sender_name,
    )
    contact_data = {'username': from_user.get('username', ''), 'name': sender_name}

    create_inbound_messages(
        channel,
        text=text,
        sender=sender_name or chat_id,
        recipient='Бот',
        chat_id=chat_id,
        message_id=external_id,
        chat_type=msg.get('chat', {}).get('type'),
        contact=contact,
        contact_data=contact_data,
    )
    return JsonResponse({'ok': True})


def _wazzup_echo_sender(m):
    """Имя сотрудника/оператора из эхо-сообщения Wazzup (ответ из другого мессенджера)."""
    for key in ('userName', 'operatorName', 'managerName', 'authorName', 'senderName',
                'user', 'operator', 'sender'):
        val = m.get(key)
        if isinstance(val, dict):
            val = val.get('name') or val.get('fullName') or val.get('username')
        if isinstance(val, str) and val.strip() and val.strip().lower() != 'crm':
            return val.strip()
    return 'CRM'


@csrf_exempt
def wazzup_webhook(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'ok'})
    try:
        # --- ВРЕМЕННОЕ ЛОГИРОВАНИЕ ---
        try:
            raw_body = request.body.decode('utf-8', errors='ignore')
            print(f"[WAZZUP] RAW: {raw_body[:4000]}")
        except Exception as e:
            print(f"[WAZZUP] LOG ERROR: {e}")
        # -----------------------------

        try:
            data = json.loads(request.body)
        except (json.JSONDecodeError, TypeError):
            return JsonResponse({'status': 'error', 'message': 'Invalid JSON'}, status=400)

        for m in data.get('messages', []):
            msg_type = (m.get('type') or 'text').lower()
            # Пропускаем системные/неподдерживаемые, но принимаем медиа
            if msg_type in ('system', 'unknown'):
                continue

            is_echo = bool(m.get('isEcho'))
            wazzup_channel_id = m.get('channelId')
            chat_id = m.get('chatId')
            chat_type = m.get('chatType', 'whatsapp')
            text = m.get('text') or ''
            message_id = m.get('messageId')

            contact_data = m.get('contact') or {}
            sender_name = contact_data.get('name') or m.get('senderName') or m.get('authorName') or ''
            phone = contact_data.get('phone') or ''
            avatar_url = contact_data.get('avatarUri') or ''
            username = contact_data.get('username') or ''
            if is_echo:
                # В эхо contact — это клиент, а отправитель — сотрудник; не подменяем имя контакта
                lookup_contact_data = {k: v for k, v in contact_data.items() if k != 'name'}
                echo_sender = _wazzup_echo_sender(m)
            else:
                lookup_contact_data = contact_data
                echo_sender = 'CRM'

            attachments = _wazzup_message_attachments(m)
            attachments_json = json.dumps(attachments, ensure_ascii=False) if attachments else None

            # Для голосовых/медиа без текста показываем понятную метку
            if not text:
                type_labels = {
                    'audio': '[Голосовое сообщение]',
                    'voice': '[Голосовое сообщение]',
                    'image': '[Изображение]',
                    'video': '[Видео]',
                    'document': '[Файл]',
                    'file': '[Файл]',
                    'sticker': '[Стикер]',
                }
                text = type_labels.get(msg_type, f'[{msg_type}]' if msg_type != 'text' else '')

            channel = Channel.objects.filter(wazzup_channel_id=wazzup_channel_id).first()
            if not channel:
                print(f"[WAZZUP] SKIP unknown channelId={wazzup_channel_id} isEcho={is_echo}")
                continue

            # Сначала ищем контакт в карточке компании клиента (по chatId/телефону/username)
            company_contact = find_company_contact(
                chat_id=chat_id, phone=phone, username=username,
                name=lookup_contact_data.get('name') or '',
            )
            contact = company_contact or ContactPerson.objects.filter(external_chat_id=chat_id).first()
            if not is_echo:
                if not contact:
                    contact = ContactPerson.objects.create(
                        full_name=sender_name or chat_id,
                        phone=phone or (chat_id if chat_id and chat_id[0].isdigit() else None),
                        external_chat_id=chat_id,
                        avatar_url=avatar_url or None,
                        company=None,
                    )
                else:
                    changed = []
                    if sender_name and contact.full_name != sender_name:
                        contact.full_name = sender_name
                        changed.append('full_name')
                    if phone and contact.phone != phone:
                        contact.phone = phone
                        changed.append('phone')
                    if avatar_url and contact.avatar_url != avatar_url:
                        contact.avatar_url = avatar_url
                        changed.append('avatar_url')
                    if changed:
                        contact.save(update_fields=changed)

            # Входящие: по одной копии на открытую сделку компании.
            # Echo (isEcho=true): исходящее, отправленное не из CRM (другой мессенджер/телефон) —
            # сохраняем как out, чтобы в CRM была полная переписка.
            saved = create_inbound_messages(
                channel,
                text=text,
                sender=echo_sender if is_echo else (sender_name or chat_id),
                recipient=chat_id if is_echo else 'CRM',
                chat_id=chat_id,
                message_id=message_id,
                chat_type=chat_type,
                contact=contact,
                contact_data=lookup_contact_data,
                attachments=attachments_json,
                direction='out' if is_echo else 'in',
            )
            print(f"[WAZZUP] SAVED dir={'out' if is_echo else 'in'} "
                  f"messageId={message_id} chatId={chat_id} rows={len(saved)}")

        return JsonResponse({'status': 'ok'})

    except Exception:
        log_path = os.path.join(settings.BASE_DIR, 'wazzup_webhook_error.log')
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(f"\n=== {time.time()} ===\n")
            f.write(traceback.format_exc())
        return JsonResponse({'status': 'error', 'message': 'internal error'}, status=500)


@login_required
def send_message_view(request, channel_id):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Только POST'}, status=405)

    channel = get_object_or_404(Channel, id=channel_id)

    text = (request.POST.get('text') or '').strip()
    recipient = (request.POST.get('recipient') or '').strip()
    files = request.FILES.getlist('file') or request.FILES.getlist('attachments')

    if not text and not files:
        return JsonResponse({'status': 'error', 'message': 'Требуется текст или файл'}, status=400)

    author_name = request.user.get_full_name() or request.user.username

    reply_chat_type = None
    attach_list = []
    saved_files = []
    result = None

    # --- EMAIL ---
    if channel.channel_type == 'email':
        _, to_email = parseaddr(recipient)
        if not to_email:
            to_email = recipient

        signature = f"\n\n--\nС уважением,\n{author_name}\nОтвет сформирован в сервисе Таможенная CRM"
        result = send_email_message(
            channel,
            to_email,
            'Сообщение из CRM',
            text + signature,
            attachments=files,
        )
        saved_files = _save_uploaded_message_files(files)

    # --- Telegram напрямую (без Wazzup) ---
    elif channel.channel_type == 'telegram' and not channel.wazzup_api_key:
        result = send_telegram_message(channel, recipient, text, attachments=files)
        saved_files = _save_uploaded_message_files(files)

    # --- Wazzup (WhatsApp / Telegram / Avito / Max) ---
    elif channel.channel_type in ('telegram', 'whatsapp', 'avito', 'max'):
        # Сохраняем файлы ДО отправки, чтобы получить публичные URL
        saved_files = _save_uploaded_message_files(files)

        # Подпись сотрудника в текст (для мессенджеров)
        text_with_signature = f"{author_name}:\n{text}\n---\n Таможенная CRM" if text else ''

        # Отвечаем в тот же чат/группу, откуда пришло входящее сообщение
        last_in = Message.objects.filter(
            channel=channel, external_chat_id=recipient, direction='in',
        ).exclude(chat_type__isnull=True).exclude(chat_type='').order_by('-id').first()
        reply_chat_type = last_in.chat_type if last_in else None
        if channel.channel_type == 'telegram' and str(recipient).strip().startswith('-') and not reply_chat_type:
            reply_chat_type = 'telegroup'

        # Wazzup: нельзя одновременно text и contentUri — отправляем отдельными запросами
        errors = []
        message_id = None
        if text_with_signature:
            r = send_wazzup_message(channel, recipient, text_with_signature, chat_type=reply_chat_type)
            if not r.get('success'):
                errors.append(f"Текст: {r.get('error')}")
            else:
                message_id = r.get('message_id')
                reply_chat_type = r.get('chatType') or reply_chat_type
        for item in saved_files:
            r = send_wazzup_message(channel, recipient, '', content_uri=item['content_uri'], chat_type=reply_chat_type)
            if not r.get('success'):
                errors.append(f"Файл: {r.get('error')}")
            else:
                message_id = r.get('message_id') or message_id
                reply_chat_type = r.get('chatType') or reply_chat_type
        if not text_with_signature and not saved_files:
            errors.append('Пустое сообщение')
        result = {'success': not errors, 'error': '; '.join(errors), 'message_id': message_id}

    else:
        return JsonResponse({'status': 'error', 'message': f'Канал {channel.channel_type} не поддерживается'}, status=400)

    attach_list = [{'name': item['name'], 'url': item['url']} for item in saved_files]
    attach_data = json.dumps(attach_list, ensure_ascii=False) if attach_list else None

    if result.get('success'):
        Message.objects.create(
            channel=channel,
            direction='out',
            sender='CRM',
            recipient=recipient,
            external_chat_id=recipient,
            chat_type=reply_chat_type if channel.channel_type not in ('email',) else None,
            text=text,
            external_id=result.get('message_id'),
            author=request.user,
            attachments=attach_data,
        )
        return JsonResponse({'status': 'success'})

    err = result.get('error', 'Ошибка отправки')
    err = wazzup_error_message(err)
    return JsonResponse(
        {'status': 'error', 'message': err},
        status=200,
    )

def send_wazzup_message(channel, chat_id, text='', content_uri=None, chat_type=None):
    """Wrapper: send via Wazzup24 v3. Delegates to services_messaging implementation."""
    from crm.services_messaging import send_wazzup_message as _svc_send_wazzup_message
    return _svc_send_wazzup_message(channel, chat_id, text=text, content_uri=content_uri, chat_type=chat_type)

@login_required
def fetch_emails(request, channel_id):
    channel = get_object_or_404(Channel, id=channel_id, channel_type='email')
    if not all([channel.imap_server, channel.email_login, channel.email_password]):
        return JsonResponse({'status': 'error', 'message': 'IMAP не настроен'}, status=400)

    def decode_mime_header(header_value):
        if not header_value: return ""
        try:
            decoded_parts = decode_header(header_value)
            result = ""
            for part, encoding in decoded_parts:
                if isinstance(part, bytes):
                    result += part.decode(encoding or 'utf-8', errors='ignore')
                else:
                    result += part
            return result
        except Exception:
            return header_value

    mail = None
    count = 0
    try:
        mail = imaplib.IMAP4_SSL(channel.imap_server, channel.imap_port or 993)
        mail.login(channel.email_login, channel.email_password)
        mail.select('INBOX')
        status, data = mail.search(None, 'UNSEEN')
        
        if status != 'OK':
            return JsonResponse({'status': 'error', 'message': 'Не удалось получить список писем'}, status=500)

        # Папка для вложений
        attach_dir = os.path.join(settings.MEDIA_ROOT, 'email_attachments')
        os.makedirs(attach_dir, exist_ok=True)

        for num in data[0].split():
            status, msg_data = mail.fetch(num, '(RFC822)')
            if status != 'OK': 
                continue
            
            msg = email.message_from_bytes(msg_data[0][1])
            
            subject = decode_mime_header(msg['Subject'])
            sender = decode_mime_header(msg['From'])

            body = ''
            attach_list = []

            if msg.is_multipart():
                for part in msg.walk():
                    content_type = part.get_content_type()
                    content_disposition = str(part.get("Content-Disposition"))

                    if content_type == 'text/html':
                        try:
                            body = part.get_payload(decode=True).decode('utf-8', errors='ignore')
                        except:
                            body = part.get_payload(decode=True).decode('cp1251', errors='ignore')
                    
                    elif part.get_filename() is not None or "attachment" in content_disposition:
                        filename = part.get_filename()
                        if filename:
                            filename = decode_mime_header(filename)
                            filename = re.sub(r'[^\w\.-]', '_', filename)
                            filepath = os.path.join(attach_dir, filename)
                            with open(filepath, 'wb') as f:
                                f.write(part.get_payload(decode=True))
                            url = f"{settings.MEDIA_URL}email_attachments/{filename}"
                            attach_list.append({'name': filename, 'url': url})

            if body:
                body = re.sub(r'<style.*?>.*?</style>', '', body, flags=re.DOTALL)
                body = re.sub(r'<script.*?>.*?</script>', '', body, flags=re.DOTALL)
                body = re.sub(r'<br\s*/?>', '\n', body)
                body = re.sub(r'<[^>]+>', '', body)
                body = body.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"')
                body = re.sub(r'\n\s*\n', '\n\n', body)

            # --- ПОИСК КОНТАКТА КОМПАНИИ И ПРИВЯЗКА КО ВСЕМ ОТКРЫТЫМ СДЕЛКАМ ---
            contact = find_company_contact(email=sender)
            company = contact.company if contact else Company.objects.filter(email__icontains=sender).first()

            create_inbound_messages(
                channel,
                sender=parseaddr(sender)[1] or sender,
                recipient=channel.email_login,
                chat_id=parseaddr(sender)[1] or sender,
                message_id=msg.get('Message-ID'),
                chat_type='email',
                text=f"Тема: {subject}\n\n{body.strip()}",
                contact=contact,
                company=company,
                contact_data={'email': parseaddr(sender)[1] or sender},
                attachments=json.dumps(attach_list) if attach_list else None,
            )
            count += 1
            
        return JsonResponse({'status': 'success', 'loaded': count})
        
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)
    finally:
        # ВАЖНО: Всегда закрываем соединение
        if mail:
            try:
                mail.logout()
            except:
                pass


# ============================================================
#  ЗАРПЛАТА
# ============================================================
@login_required
def my_salary(request):
    active_tab = request.GET.get('tab', 'salary')
    if active_tab == 'works':
        return _my_works_tab(request)

    year = int(request.GET.get('year', timezone.now().year))
    if year < 2000 or year > 2100: year = timezone.now().year

    # 1. Получаем должности сотрудника
    my_positions = EmployeePosition.objects.filter(user=request.user, is_active=True).select_related('position')
    
    # 2. Получаем правила комиссий для этих должностей
    my_rules = CommissionRule.objects.filter(position__in=[p.position for p in my_positions], is_active=True)

    salaries = Salary.objects.filter(user=request.user, year=year)
    by_month = {s.month: s for s in salaries}

    months_data = []
    for m in range(1, 13):
        s = by_month.get(m)
        
        # Считаем сумму штрафов за этот месяц
        penalties_sum = Penalty.objects.filter(
            user=request.user, date__year=year, date__month=m
        ).aggregate(Sum('amount'))['amount__sum'] or 0

        # Считаем итог "К доплате" с учетом штрафов
        if s:
            to_pay_val = (s.accrued or 0) + (s.bonus or 0) - penalties_sum - (s.paid or 0)
        else:
            to_pay_val = 0 - penalties_sum

        months_data.append({
            'month': m, 'name': MONTH_NAMES[m],
            'accrued': s.accrued if s else 0,
            'bonus': s.bonus if s else 0,
            'penalty': penalties_sum,
            'paid': s.paid if s else 0,
            'to_pay': to_pay_val,
            'has_data': bool(s),
        })

    total_accrued = sum(x['accrued'] for x in months_data)
    total_paid = sum(x['paid'] for x in months_data)

    return render(request, 'crm/my_salary.html', {
        'year': year, 'prev_year': year - 1, 'next_year': year + 1,
        'months_data': months_data,
        'total_accrued': total_accrued, 'total_paid': total_paid,
        'active_tab': active_tab,
        'my_positions': my_positions,
        'my_rules': my_rules,
    })


def _my_works_tab(request):
    """Вкладка «Мои работы»: поиск, фильтры, периоды и выгрузка в Excel."""
    params = request.GET
    works_qs = my_works.build_my_works_queryset(request.user, params)
    _date_from, _date_to, period, period_label = my_works.resolve_period(params)

    if params.get('export') == 'excel':
        return my_works.export_my_works_excel(works_qs, period)

    works_count = works_qs.count()
    works_total = works_qs.aggregate(total=Sum('amount'))['total'] or 0
    works_page = Paginator(works_qs, 50).get_page(params.get('page'))
    for deal in works_page:
        deal.works_doc_summary = my_works.work_document_summary(deal)

    return render(request, 'crm/my_salary.html', {
        'active_tab': 'works',
        'works_page': works_page,
        'works_count': works_count,
        'works_total': works_total,
        'works_period': period,
        'works_period_label': period_label,
        'works_export_url': my_works.build_works_export_url(params),
        'works_options': {
            'periods': my_works.PERIOD_CHOICES,
            'work_types': WORK_TYPES,
            'stages': PipelineStage.objects.all(),
            'companies': Company.objects.filter(deals__responsible=request.user).distinct().order_by('name'),
            'brokers': Broker.objects.all().order_by('name'),
            'closing_status': Deal.CLOSING_STATUS_CHOICES,
            'result_codes': Deal.RESULT_CODE_CHOICES,
            'payment_types': Deal.PAYMENT_TYPE_CHOICES,
            'checklist_types': Deal.CHECKLIST_TYPE_CHOICES,
        },
    })


@login_required
def payroll(request):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied
    year = int(request.GET.get('year', timezone.now().year))
    month = int(request.GET.get('month', timezone.now().month))

    users = User.objects.filter(is_active=True).order_by('username')
    rows = []
    for u in users:
        s = Salary.objects.filter(user=u, year=year, month=month).first()
        earned = Deal.objects.filter(
            responsible=u, is_paid=True,
            created_at__year=year, created_at__month=month,
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        
        penalties_sum = Penalty.objects.filter(
            user=u, date__year=year, date__month=month
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        
        # Считаем "К доплате" с учетом штрафов
        if s:
            total_to_pay = (s.accrued or 0) + (s.bonus or 0) - penalties_sum - (s.paid or 0)
        else:
            total_to_pay = 0

        rows.append({
            'user': u, 
            'salary': s, 
            'earned': earned, 
            'penalties_sum': penalties_sum,
            'total_to_pay': total_to_pay, # <--- передаем в шаблон
        })

    return render(request, 'crm/payroll.html', {
        'rows': rows, 'year': year, 'month': month,
        'month_name': MONTH_NAMES[month],
        'prev_month': month - 1 if month > 1 else 12,
        'next_month': month + 1 if month < 12 else 1,
        'prev_year_link': year - 1 if month == 1 else year,
        'next_year_link': year + 1 if month == 12 else year,
    })


@login_required
def payroll_edit(request, user_id):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied
    employee = get_object_or_404(User, id=user_id)
    year = int(request.GET.get('year', timezone.now().year))
    month = int(request.GET.get('month', timezone.now().month))

    salary, _ = Salary.objects.get_or_create(user=employee, year=year, month=month)

    if request.method == 'POST':
        form = SalaryForm(request.POST, instance=salary)
        if form.is_valid():
            form.save()
            return redirect(f"{reverse('payroll')}?year={year}&month={month}")
    else:
        form = SalaryForm(instance=salary)

    return render(request, 'crm/payroll_edit.html', {
        'form': form, 'employee': employee,
        'year': year, 'month': month,
        'month_name': MONTH_NAMES[month], 'salary': salary,
    })

# ============================================================
#  АВТОНАЧИСЛЕНИЕ ЗАРПЛАТЫ
# ============================================================

@login_required
def payroll_auto_calculate(request):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied
    if request.method != 'POST':
        return redirect('payroll')
        
    year = int(request.POST.get('year', timezone.now().year))
    month = int(request.POST.get('month', timezone.now().month))

    # Считаем общий оборот фирмы (сумма всех оплаченных сделок за месяц)
    total_turnover = Deal.objects.filter(
        is_paid=True, 
        payment_date__year=year, 
        payment_date__month=month
    ).aggregate(Sum('amount'))['amount__sum'] or 0

    updated_count = 0

    for user in User.objects.filter(is_active=True):
        # Считаем сделки, которые были ЗАКРЫТЫ в этом месяце (вне зависимости от оплаты)
        user_deals = Deal.objects.filter(
            responsible=user, 
            closing_status='won', # Или просто exclude(closing_status='lost')
            end_date__year=year, 
            end_date__month=month,
        )
        
        if not user_deals.exists() and not user.positions.exists():
            continue # Пропускаем, если нет ни сделок, ни должностей

        accrued_sum = 0

        # Проверяем правила для должностей сотрудника
        user_positions = user.positions.filter(is_active=True)
        
        for pos in user_positions:
            # Ищем правило для этой должности
            rule = CommissionRule.objects.filter(position=pos.position, is_active=True).first()
            
            # Или персональное правило для сотрудника
            if not rule:
                rule = CommissionRule.objects.filter(user=user, is_active=True).first()

            if rule:
                if rule.calc_type == 'fixed':
                    accrued_sum += float(rule.fixed_amount or 0)
                elif rule.calc_type == 'turnover':
                    accrued_sum += float(total_turnover) * float(rule.percent or 0) / 100
                elif rule.calc_type == 'deal':
                    # Считаем от сделок этого сотрудника
                    deal_sum = user_deals.aggregate(Sum('amount'))['amount__sum'] or 0
                    accrued_sum += float(deal_sum) * float(rule.percent or 0) / 100

        # Если правил нет, но есть сделки — считаем по старинке (10%)
        if accrued_sum == 0 and user_deals.exists():
            deal_sum = user_deals.aggregate(Sum('amount'))['amount__sum'] or 0
            accrued_sum = float(deal_sum) * 0.10

        if accrued_sum > 0:
            salary, _ = Salary.objects.get_or_create(user=user, year=year, month=month)
            salary.accrued = accrued_sum
            salary.save()
            updated_count += 1

    flash_messages.success(request, f'Рассчитано для {updated_count} сотрудников.')
    return redirect(f"{reverse('payroll')}?year={year}&month={month}")


# ============================================================
#  КОМИССИИ
# ============================================================

def can_manage_commissions(user):
    return user.is_superuser or user.groups.filter(name='finance').exists()


@login_required
def commission_rules(request):
    if not can_manage_commissions(request.user):
        raise PermissionDenied

    rules = CommissionRule.objects.all().order_by('-is_active', 'user__username', 'work_type')

    if request.method == 'POST':
        user_id = request.POST.get('user')
        position_id = request.POST.get('position') # Если добавите выбор должности
        work_type = request.POST.get('work_type') or None
        calc_type = request.POST.get('calc_type', 'deal')
        percent = request.POST.get('percent')
        fixed_amount = request.POST.get('fixed_amount')
        is_active = 'is_active' in request.POST

        try:
            percent_val = float(percent) if percent else 0
            fixed_val = float(fixed_amount) if fixed_amount else 0
            
            CommissionRule.objects.create(
                user_id=user_id if user_id else None,
                position_id=position_id if position_id else None,
                work_type=work_type if work_type else None,
                calc_type=calc_type,
                percent=percent_val,
                fixed_amount=fixed_val,
                is_active=is_active,
                created_by=request.user,
            )
            flash_messages.success(request, 'Правило добавлено.')
        except (ValueError, TypeError):
            flash_messages.error(request, 'Некорректные данные.')

        return redirect('commission_rules')

    return render(request, 'crm/commission_rules.html', {
        'rules': rules,
        'users': User.objects.filter(is_active=True).order_by('username'),
        'work_types': WORK_TYPES,
        'positions': Position.objects.all(), # Передаем должности
    })


@login_required
def commission_rule_delete(request, rule_id):
    if not can_manage_commissions(request.user):
        raise PermissionDenied
    rule = get_object_or_404(CommissionRule, id=rule_id)
    rule.delete()
    flash_messages.success(request, 'Правило удалено.')
    return redirect('commission_rules')


@login_required
def stage_list(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    return redirect('/admin/crm/pipelinestage/')


# ============================================================
#  КАДРЫ и СТРУКТУРА КОМПАНИИ
# ============================================================
@login_required
@module_required('hr', "Модуль отключён")
def hr_management(request):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied

    active_tab = request.GET.get('tab', 'positions')
    today = timezone.now().date()
    upcoming_birthdays = []
    
    # Ищем директора для постановки задач
    director = User.objects.filter(is_superuser=True).first()

    for profile in UserProfile.objects.filter(birth_date__isnull=False):
        bday = profile.birth_date.replace(year=today.year)
        if bday < today: bday = bday.replace(year=today.year + 1)
        days_left = (bday - today).days
        
        if 0 <= days_left <= 30:
            emp_name = profile.user.get_full_name() or profile.user.username
            upcoming_birthdays.append({'name': emp_name, 'type': 'Сотрудник', 'date': bday, 'days_left': days_left})
            
            # Если ДР через 3 дня — ставим задачу директору
            if days_left == 3 and director:
                task_desc = f"Поздравить с днём рождения: {emp_name}"
                task_exists = Task.objects.filter(
                    description=task_desc, 
                    due_date__date=today,
                    assigned_to=director
                ).exists()
                
                if not task_exists:
                    Task.objects.create(
                        deal=None,
                        description=task_desc,
                        due_date=timezone.now() + datetime.timedelta(days=1),
                        assigned_to=director,
                        assigned_by=director,
                        task_type='other'
                    )

    for child in Child.objects.filter(birth_date__isnull=False).select_related('employee__user'):
        bday = child.birth_date.replace(year=today.year)
        if bday < today: bday = bday.replace(year=today.year + 1)
        days_left = (bday - today).days
        
        if 0 <= days_left <= 30:
            parent_name = child.employee.user.username
            upcoming_birthdays.append({'name': f"{child.name} (ребенок {parent_name})", 'type': 'Ребенок', 'date': bday, 'days_left': days_left})
            
            # Если ДР ребенка через 3 дня — ставим задачу
            if days_left == 3 and director:
                task_desc = f"Поздравить ребенка сотрудника {parent_name} с днём рождения: {child.name}"
                task_exists = Task.objects.filter(
                    description=task_desc, 
                    due_date__date=today,
                    assigned_to=director
                ).exists()
                
                if not task_exists:
                    Task.objects.create(
                        deal=None,
                        description=task_desc,
                        due_date=timezone.now() + datetime.timedelta(days=1),
                        assigned_to=director,
                        assigned_by=director,
                        task_type='other'
                    )

    upcoming_birthdays.sort(key=lambda x: x['days_left'])

    if active_tab == 'positions':
        # prefetch_related подгружает сотрудников для каждой должности
        positions = Position.objects.prefetch_related('employees__user').all()
        return render(request, 'crm/hr_management.html', {'active_tab': 'positions', 'positions': positions, 'upcoming_birthdays': upcoming_birthdays})
    elif active_tab == 'employees':
        employees = User.objects.filter(is_active=True).select_related('profile').prefetch_related('profile__children')
        return render(request, 'crm/hr_management.html', {'active_tab': 'employees', 'employees': employees, 'upcoming_birthdays': upcoming_birthdays})
    elif active_tab == 'penalties':
        penalties = Penalty.objects.select_related('user', 'deal').order_by('-date')
        return render(request, 'crm/hr_management.html', {'active_tab': 'penalties', 'penalties': penalties, 'upcoming_birthdays': upcoming_birthdays})

@login_required
def company_map(request):
    from hr.models import Position
    from django.utils.html import escape

    positions = list(Position.objects.prefetch_related('employees__user__profile').all())
    pos_html = {}

    for pos in positions:
        name = escape(pos.name)
        emps = [emp for emp in pos.employees.all() if emp.is_active]

        employees_html = ""
        if emps:
            lines = []
            for emp in emps:
                emp_name = emp.user.get_full_name() or emp.user.username
                lines.append(escape(emp_name))
            employees_html = (
                "<div class='emps'>"
                + "<br/>".join(f"&#128100; {n}" for n in lines)
                + "</div>"
            )

        # ВАЖНО: экранируем двойные кавычки внутри метки,
        # иначе Mermaid примет их за закрытие строки
        content = f"<b>{name}</b>{employees_html}"
        content = content.replace('"', "&quot;")
        pos_html[pos.id] = content

    lines = ["graph TD"]
    # Один валидный classDef (без CSS-свойств вроде text-align)
    lines.append("    classDef default fill:#f9f9f9,stroke:#333,stroke-width:1px,color:#333,rx:5px,ry:5px;")

    for pos in positions:
        content = pos_html[pos.id]
        if pos.parent:
            parent_content = pos_html[pos.parent.id]
            lines.append(f'    P{pos.parent.id}["{parent_content}"] --> P{pos.id}["{content}"]')
        else:
            lines.append(f'    P{pos.id}["{content}"]')

    mermaid_code = "\n".join(lines)

    return render(request, 'crm/company_map.html', {
        'mermaid_code': mermaid_code,
    })

@login_required
def position_edit(request, position_id=None):
    if not (request.user.is_superuser or request.user.is_staff): raise PermissionDenied
    position = get_object_or_404(Position, id=position_id) if position_id else None
    if request.method == 'POST':
        form = PositionForm(request.POST, request.FILES, instance=position)
        if form.is_valid():
            form.save()
            flash_messages.success(request, 'Должность сохранена.')
            return redirect(f"{reverse('hr_management')}?tab=positions")
    else:
        form = PositionForm(instance=position)
    return render(request, 'crm/registry_form.html', {'form': form, 'title': 'Должность', 'back_url': f"{reverse('hr_management')}?tab=positions"})

@login_required
def penalty_edit(request, penalty_id=None):
    if not (request.user.is_superuser or request.user.is_staff): raise PermissionDenied
    penalty = get_object_or_404(Penalty, id=penalty_id) if penalty_id else None
    if request.method == 'POST':
        form = PenaltyForm(request.POST, instance=penalty)
        if form.is_valid():
            p = form.save(commit=False)
            p.created_by = request.user
            p.save()
            flash_messages.success(request, 'Штраф зафиксирован.')
            return redirect(f"{reverse('hr_management')}?tab=penalties")
    else:
        form = PenaltyForm(instance=penalty)
    return render(request, 'crm/registry_form.html', {'form': form, 'title': 'Штраф', 'back_url': f"{reverse('hr_management')}?tab=penalties"})

@login_required
def assign_position(request, user_id):
    if not (request.user.is_superuser or request.user.is_staff): raise PermissionDenied
    user = get_object_or_404(User, id=user_id)
    if request.method == 'POST':
        form = EmployeePositionForm(request.POST)
        if form.is_valid():
            emp_pos = form.save(commit=False)
            emp_pos.user = user
            emp_pos.save()
            flash_messages.success(request, f'Должность назначена сотруднику {user.username}.')
            return redirect(f"{reverse('hr_management')}?tab=employees")
    else:
        form = EmployeePositionForm(initial={'user': user})
    return render(request, 'crm/registry_form.html', {'form': form, 'title': f'Назначить должность: {user.username}', 'back_url': f"{reverse('hr_management')}?tab=employees"})

@login_required
def remove_position(request, emp_pos_id):
    if not (request.user.is_superuser or request.user.is_staff): raise PermissionDenied
    emp_pos = get_object_or_404(EmployeePosition, id=emp_pos_id)
    emp_pos.delete()
    flash_messages.success(request, 'Должность снята с сотрудника.')
    return redirect(f"{reverse('hr_management')}?tab=employees")


# ============================================================
#  ОЗНАКОМЛЕНИЕ
# ============================================================
@login_required
def view_instruction(request, emp_pos_id):
    emp_pos = get_object_or_404(EmployeePosition, id=emp_pos_id, user=request.user)
    if request.method == 'POST':
        emp_pos.is_instructed = True
        emp_pos.instructed_at = timezone.now()
        emp_pos.save()
        flash_messages.success(request, 'Вы успешно ознакомились с должностной инструкцией.')
        return redirect('profile_settings')
    return render(request, 'crm/view_instruction.html', {'emp_pos': emp_pos})


# ============================================================
#  СПРАВОЧНИК
# ============================================================
@login_required
@module_required('references', "Справочник отключён")
def reference_list(request):
    articles = ReferenceArticle.objects.filter(is_published=True)
    return render(request, 'crm/reference_list.html', {'articles': articles})

@login_required
@module_required('references', "Справочник отключён")
def reference_detail(request, article_id):
    article = get_object_or_404(ReferenceArticle, id=article_id)
    return render(request, 'crm/reference_detail.html', {'article': article})


# ============================================================
#  ЧЕК-ЛИСТЫ
# ============================================================
@login_required
def checklist_start(request, section_code):
    if section_code not in ['sec1', 'sec2', 'sec3']:
        return redirect('dashboard')
        
    block = QuestionBlock.objects.filter(section=section_code).first()
    if not block:
        flash_messages.error(request, 'В этом разделе еще нет вопросов.')
        return redirect('dashboard')

    first_q = ChecklistQuestion.objects.filter(block=block).order_by('order', 'id').first()
    if not first_q:
        flash_messages.error(request, 'В этом разделе еще нет вопросов.')
        return redirect('dashboard')

    request.session[f'checklist_{section_code}_current'] = first_q.ext_id or first_q.id
    return redirect('checklist_view', section_code=section_code)

@login_required
def checklist_view(request, section_code):
    db_section_map = {
        'sec1': 'sec1',
        'sec2': 'sec2',
        'sec3': 'sec3',
    }
    if section_code not in db_section_map:
        return redirect('dashboard')
        
    db_section = db_section_map[section_code]
    
    block = QuestionBlock.objects.filter(section=db_section).first()
    if not block:
        flash_messages.error(request, 'Данные для этого раздела не найдены в базе.')
        return redirect('dashboard')

    # Вопросы из модели ChecklistQuestion (для этого блока)
    questions = ChecklistQuestion.objects.filter(block=block).order_by('order', 'id')
    if not questions.exists():
        flash_messages.error(request, 'В этом разделе ещё нет вопросов.')
        return redirect('dashboard')

    # Словарь: ext_id -> вопрос (или id -> вопрос)
    questions_by_ext = {q.ext_id: q for q in questions if q.ext_id}
    questions_by_id = {q.id: q for q in questions}

    current_q_id = request.session.get(f'checklist_{section_code}_current')

    if not current_q_id:
        first_q = questions.first()
        request.session[f'checklist_{section_code}_current'] = first_q.ext_id or first_q.id
        current_q_id = first_q.ext_id or first_q.id

    # Ищем вопрос: сначала по ext_id (строка 'q1'), потом по id (число)
    question = questions_by_ext.get(str(current_q_id)) or questions_by_id.get(current_q_id)
    if not question:
        return redirect('dashboard')

    # Обработка POST (выбор ответа)
    if request.method == 'POST':
        answer_label = request.POST.get('answer_label')
        selected_answer = question.answers.filter(label=answer_label).first()

        if selected_answer:
                action_type = selected_answer.type
                next_question = selected_answer.next_question   # FK
                next_id = selected_answer.next_id               # строка

                if action_type == 'stop':
                    return render(request, 'crm/checklist_stop.html', {...})

                if action_type == 'info' and selected_answer.message:
                    flash_messages.info(request, selected_answer.message)

                if next_question:
                    request.session[f'checklist_{section_code}_current'] = next_question.ext_id or next_question.id
                    return redirect('checklist_view', section_code=section_code)

                if next_id == 'to_main':
                    return redirect('dashboard')
                elif next_id and (next_id in questions_by_ext or next_id in questions_by_id):
                    request.session[f'checklist_{section_code}_current'] = next_id
                    return redirect('checklist_view', section_code=section_code)
                elif next_id == 'to_section2':
                    return redirect('checklist_start', section_code='sec2')
                elif next_id == 'to_section3':
                    return redirect('checklist_start', section_code='sec3')
                elif next_id == 'to_section4':
                    return redirect('checklist_start', section_code='sec4')
                elif next_id == 'goto_ref':
                    flash_messages.info(request, "Этот вопрос решается в Справочнике.")
                    return redirect('reference_list')
                elif next_id == 'retry':
                    return redirect('checklist_view', section_code=section_code)
                else:
                    return render(request, 'crm/checklist_finish.html', {'section_code': section_code})

    return render(request, 'crm/checklist_view.html', {
        'question': question, 
        'section_code': section_code,
        'section_block': block,
    })

@login_required
def upload_doc_to_checklist(request, item_id):
    item = get_object_or_404(DocumentChecklistItem, id=item_id)
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        # Создаем документ и привязываем к сделке
        doc = Document.objects.create(
            deal=item.deal,
            file=file,
            doc_type=item.name, # Название документа из чек-листа
            uploaded_by=request.user
        )
        # Привязываем к чек-листу
        item.file = doc
        item.is_received = True
        if request.POST.get('doc_number'): item.doc_number = request.POST.get('doc_number')
        if request.POST.get('doc_date'): item.doc_date = request.POST.get('doc_date')
        item.save()
        
        flash_messages.success(request, 'Документ загружен в чек-лист.')
    return redirect('deal_detail', deal_id=item.deal.id)

@login_required
def mark_doc_missing(request, item_id):
    item = get_object_or_404(DocumentChecklistItem, id=item_id)
    if request.method == 'POST':
        reason = request.POST.get('reason')
        item.missing_reason = reason
        item.is_received = True # Считаем, что пункт "закрыт" (документа нет)
        item.save()
        
        # Пересчитываем прогресс для этой сделки (на всякий случай)
        deal = item.deal
        op_type = deal.checklist_type
        total = deal.checklist.filter(operation_type=op_type).count()
        received = deal.checklist.filter(operation_type=op_type, is_received=True).count()
        percent = int((received / total) * 100) if total > 0 else 0
        
        return JsonResponse({
            'status': 'success', 
            'percent': percent, 
            'received': received, 
            'total': total
        })
    return redirect('deal_detail', deal_id=item.deal.id)

# ============================================================
#  ТЕСТИРОВАНИЕ
# ============================================================
@login_required
@module_required('messaging', "Модуль отключён")
def quiz_start(request):
    """Страница выбора тематики теста."""
    from quizzes.models import QuizCategory
    
    categories = QuizCategory.objects.filter(is_active=True).order_by('order', 'name')
    
    return render(request, 'crm/quiz_start.html', {
        'categories': categories,
    })


@login_required
def quiz_begin(request, category_id):
    """Начинает тест по выбранной категории."""
    from quizzes.models import QuizCategory, QuizQuestion
    
    category = get_object_or_404(QuizCategory, id=category_id, is_active=True)
    
    question_ids = list(
        QuizQuestion.objects.filter(category=category).values_list('id', flat=True)
    )
    
    if not question_ids:
        flash_messages.warning(request, f'В тематике «{category.name}» пока нет вопросов.')
        return redirect('quiz_start')
    
    random.shuffle(question_ids)
    
    request.session['quiz_questions'] = question_ids
    request.session['quiz_current_idx'] = 0
    request.session['quiz_correct'] = 0
    request.session['quiz_details'] = []
    request.session['quiz_category_id'] = category.id
    
    return redirect('quiz_view')

@login_required
def quiz_view(request):
    questions_ids = request.session.get('quiz_questions', [])
    current_idx = request.session.get('quiz_current_idx', 0)

    if not questions_ids or current_idx >= len(questions_ids):
        return redirect('quiz_finish')

    q_id = questions_ids[current_idx]
    question = get_object_or_404(QuizQuestion, id=q_id)

    if request.method == 'POST':
        option_id = request.POST.get('option_id')
        option = get_object_or_404(QuizOption, id=option_id, question=question)
        if option.is_correct:
            request.session['quiz_correct'] += 1
        
        details = request.session.get('quiz_details', [])
        details.append({'question': question.title, 'answer': option.text, 'is_correct': option.is_correct})
        request.session['quiz_details'] = details
        request.session['quiz_current_idx'] += 1

        return redirect('quiz_view')

    return render(request, 'crm/quiz_view.html', {'question': question, 'current': current_idx + 1, 'total': len(questions_ids)})

@login_required
def quiz_finish(request):
    correct = request.session.get('quiz_correct', 0)
    total = len(request.session.get('quiz_questions', []))
    details = request.session.get('quiz_details', [])
    percent = int((correct / total) * 100) if total > 0 else 0

    category_id = request.session.get('quiz_category_id')
    category = None
    if category_id:
        from quizzes.models import QuizCategory
        category = QuizCategory.objects.filter(id=category_id).first()
    
    QuizResult.objects.create(
        user=request.user,
        category=category,   # <-- НОВОЕ
        score=correct,
        total_questions=total,
        details={'answers': details}
    )

    if percent >= 75:
        status = "успешно"
    else:
        status = "с ошибками"
    flash_messages.info(request, f'Сотрудник {request.user.username} прошел тест на {percent}% ({status}).')

    return render(request, 'crm/quiz_finish.html', {
        'correct': correct, 'total': total, 'percent': percent, 'details': details
    })


@login_required
def my_quiz_results(request):
    results = QuizResult.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'crm/my_quiz_results.html', {'results': results})


@login_required
def all_quiz_results(request):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied

    results = QuizResult.objects.all().select_related('user').order_by('-created_at')
    
    user_id = request.GET.get('user')
    if user_id:
        results = results.filter(user_id=user_id)

    category_id = request.GET.get('category')   # <-- НОВОЕ
    if category_id:
        results = results.filter(category_id=category_id)

    employees = User.objects.filter(quiz_results__isnull=False).distinct()
    categories = QuizCategory.objects.filter(is_active=True)

    return render(request, 'crm/all_quiz_results.html', {
        'results': results,
        'employees': employees,
        'categories': categories,
        'selected_user': user_id,
        'selected_category': category_id,
    })

# ============================================================
#  ПОИСКОВИК
# ============================================================

@login_required
def global_search(request):
    query = request.GET.get('q', '').strip()
    
    if not query:
        return render(request, 'crm/search_results.html', {'query': '', 'results': {}})

    results = {
        'deals': [],
        'articles': [],
        'quiz': []
    }

    deals = Deal.objects.select_related('company', 'responsible').filter(
        Q(index__icontains=query) | 
        Q(title__icontains=query) | 
        Q(company__name__icontains=query) |
        Q(company__inn__icontains=query)
    )
    
    if not request.user.is_superuser:
        deals = deals.filter(responsible=request.user)
        
    results['deals'] = deals[:10]

    articles = ReferenceArticle.objects.filter(
        Q(title__icontains=query) | 
        Q(content__icontains=query)
    ).filter(is_published=True)
    results['articles'] = articles[:10]

    quiz_questions = QuizQuestion.objects.filter(
        Q(title__icontains=query) | 
        Q(explanation__icontains=query)
    )
    results['quiz'] = quiz_questions[:10]

    return render(request, 'crm/search_results.html', {
        'query': query,
        'results': results
    })

# ============================================================
#  ДЕКЛАРАЦИИ (ДТ)
# ============================================================

@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_list(request):
    if request.user.is_superuser or request.user.is_staff:
        qs = Declaration.objects.select_related('deal', 'sender', 'receiver', 'declarant').all()
    else:
        qs = Declaration.objects.select_related('deal', 'sender', 'receiver', 'declarant').filter(
            Q(declarant=request.user) | Q(access_users=request.user) | Q(deal__responsible=request.user)
        ).distinct()

    search = request.GET.get('search', '').strip()
    if search:
        qs = qs.filter(
            Q(index__icontains=search) |
            Q(deal__index__icontains=search) |
            Q(sender__name__icontains=search) |
            Q(receiver__name__icontains=search) |
            Q(declarant__username__icontains=search) |
            Q(declarant_info__icontains=search)
        )

    status_filter = request.GET.get('status', '').strip()
    if status_filter:
        qs = qs.filter(status=status_filter)

    declarant_filter = request.GET.get('declarant', '').strip()
    if declarant_filter:
        qs = qs.filter(declarant_id=declarant_filter)

    qs = qs.order_by('-created_at')

    return render(request, 'crm/declaration_list.html', {
        'declarations': qs,
        'status_choices': Declaration.STATUS_CHOICES,
        'declarants': User.objects.filter(declarations__isnull=False).distinct().order_by('username'),
        'active_status': status_filter,
        'active_declarant': declarant_filter,
        'search_query': search,
    })


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_create(request, deal_id=None):
    deal = None
    if deal_id:
        deal = get_object_or_404(Deal, id=deal_id)
        if not request.user.is_superuser and deal.responsible != request.user:
            return redirect('dashboard')

    if request.method == 'POST':
        form = DeclarationForm(request.POST)
        if form.is_valid():
            declaration = form.save(commit=False)
            declaration.deal = deal
            declaration.declarant = request.user
            if not declaration.declarant_info:
                declaration.declarant_info = request.user.get_full_name() or request.user.username
            declaration.save()
            declaration.access_users.add(request.user)

            if deal and not deal.dt_number:
                deal.dt_number = declaration.index
                deal.save(update_fields=['dt_number'])

            flash_messages.success(request, f'Декларация {declaration.index} создана.')
            return redirect('declaration_detail', declaration_id=declaration.id)
    else:
        initial = {}
        if deal:
            initial['sender'] = deal.company_id
            initial['receiver'] = deal.company_id
            initial['declarant_info'] = request.user.get_full_name() or request.user.username
        form = DeclarationForm(initial=initial)

    return render(request, 'crm/declaration_form.html', {
        'form': form,
        'deal': deal,
        'title': 'Новая декларация',
    })


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_detail(request, declaration_id):
    declaration = get_object_or_404(
        Declaration.objects.select_related('deal', 'sender', 'receiver', 'declarant'),
        id=declaration_id
    )

    if not (request.user.is_superuser or request.user.is_staff or
            declaration.declarant == request.user or
            declaration.access_users.filter(id=request.user.id).exists() or
            (declaration.deal and declaration.deal.responsible == request.user)):
        return redirect('dashboard')

    if request.method == 'POST' and request.POST.get('switch_preset'):
        new_preset = request.POST.get('preset')
        if new_preset in dict(UserProfile.DECLARATION_LAYOUT_CHOICES):
            profile, _ = UserProfile.objects.get_or_create(user=request.user)
            profile.declaration_layout_preset = new_preset
            profile.save()
            flash_messages.success(request, 'Режим ДТ изменён.')
        return redirect('declaration_detail', declaration_id=declaration.id)

    if request.method == 'POST' and 'save_declaration' in request.POST:
        form = DeclarationForm(request.POST, instance=declaration)
        if form.is_valid():
            obj = form.save(commit=False)
            if 'dt_declaration_number' in request.POST:
                obj.gtd_number = request.POST['dt_declaration_number'].strip()[:30]
            obj.save()
            flash_messages.success(request, 'Декларация сохранена.')
            return redirect('declaration_detail', declaration_id=declaration.id)
    else:
        form = DeclarationForm(instance=declaration)

    field_settings = {
        fs.field_code: fs for fs in DeclarationFieldSettings.objects.filter(user=request.user)
    }

    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    global_settings_obj, _ = GlobalSettings.objects.get_or_create(id=1)
    preset = profile.declaration_layout_preset or global_settings_obj.declaration_layout_preset or 'ved'

    fields_rendered = []
    default_widths = {'2': 2, '8': 2, '14': 2, '19': 2}

    for code, name in DECLARATION_FIELDS.items():
        fs = field_settings.get(code)
        width = fs.width_span if (fs and fs.width_span) else default_widths.get(code, 1)
        is_visible = fs.is_visible if fs else True
        order = fs.order if (fs and fs.order) else 0
        if order == 0:
            try:
                order = int(code)
            except ValueError:
                order = 999

        fields_rendered.append({
            'code': code,
            'name': name,
            'is_visible': is_visible,
            'width_span': width,
            'order': order,
            'field': form[FORM_FIELD_MAP.get(code, '')] if code in FORM_FIELD_MAP else None,
        })
    fields_rendered.sort(key=lambda x: x['order'])

    items = list(declaration.items.all().order_by('item_number'))
    total_items = len(items)

    current_item = None
    current_index = 0
    if total_items > 0:
        item_param = request.GET.get('item')
        if item_param:
            try:
                current_index = int(item_param) - 1
            except ValueError:
                current_index = 0
            current_index = max(0, min(current_index, total_items - 1))
        else:
            current_index = 0
        current_item = items[current_index]
    item_form = DeclarationItemForm(instance=current_item) if (preset == 'ved' and current_item) else DeclarationItemForm()

    if request.method == 'POST' and 'save_item' in request.POST and preset == 'ved' and current_item:
        item_form = DeclarationItemForm(request.POST, instance=current_item)
        if item_form.is_valid():
            item_form.save()
            flash_messages.success(request, f'Товар №{current_item.item_number} сохранён.')
            return redirect(f"{reverse('declaration_detail', args=[declaration.id])}?item={current_item.item_number}")
        else:
            flash_messages.error(request, 'Ошибка при сохранении товара. Проверьте поля.')

    blank_labels = dict(DECLARATION_FIELDS, **BLANK_EXTRA_LABELS)
    blank_labels.update({
        '10': 'Страна перв. назн./посл. отпр.',
        '13': 'Поворотная ведомость',
        '27': 'Место погрузки/разгрузки',
        '28': 'Финансовые и банковские сведения',
        '49': 'Реквизиты склада',
        '52': 'Гарантия',
        '53': 'Орган (и страна) назначения',
        'B': 'Подробности подсчёта',
    })
    blank_map = {}
    blank_by_code = {}
    for code, label in blank_labels.items():
        field_name = FORM_FIELD_MAP.get(code)
        if code == '22':
            value = ' '.join(
                str(x) for x in (declaration.invoice_currency, declaration.invoice_amount)
                if x not in (None, '')
            ).strip()
        elif field_name:
            v = getattr(declaration, field_name, None)
            value = '' if v is None else str(v)
        else:
            value = ''
        blank_map[code] = {
            'code': code,
            'label': label,
            'value': value,
            'has_field': bool(field_name),
            'field_name': field_name or '',
        }
        blank_by_code['g' + str(code)] = blank_map[code]
    # совместимость
    blank_rows_rendered = []
    for row in BLANK_FORM_ROWS:
        blank_rows_rendered.append([
            {**blank_map.get(code, {'code': code, 'label': blank_labels.get(code, code), 'value': '', 'has_field': False, 'field_name': ''}), 'span': span}
            for code, span in row
        ])

    blank_items = []
    for item in items:
        rows = []
        for row in BLANK_ITEM_ROWS:
            cells = []
            for code, span in row:
                field_name = ITEM_GRAPH_FIELD_MAP.get(code)
                val = getattr(item, field_name, None) if field_name else None
                cells.append({
                    'code': code,
                    'span': span,
                    'label': blank_labels.get(code, f'Графа {code}'),
                    'field': field_name,
                    'value': '' if val is None else str(val),
                })
            rows.append(cells)
        blank_items.append({
            'id': item.id,
            'item_number': item.item_number,
            'description': item.description,
            'rows': rows,
        })

    return render(request, 'crm/declaration_detail.html', {
        'declaration': declaration,
        'form': form,
        'fields': fields_rendered,
        'items': items,
        'total_items': total_items,
        'preset': preset,
        'current_item': current_item,
        'current_index': current_index,
        'item_form': item_form,
        'blank_rows': blank_rows_rendered,
        'blank_items': blank_items,
        'blank_map': blank_by_code,
        'fields_by_code': {f['code']: f for f in fields_rendered},
        'declaration_blank_scale': getattr(profile, 'declaration_blank_scale', 0) or 0,

        'items_data_json': json.dumps([
            {
                'id': obj.id,
                'item_number': obj.item_number,
                'description': obj.description or '',
                'tnved_code': obj.tnved_code or '',
                'gross_weight': str(obj.gross_weight) if obj.gross_weight is not None else '',
                'net_weight': str(obj.net_weight) if obj.net_weight is not None else '',
                'price': str(obj.price) if obj.price is not None else '',
            }
            for obj in items
        ], ensure_ascii=False).replace('<', '\\u003c'),
    })


FORM_FIELD_MAP = {
    '1': 'declaration_type',
    '2': 'sender',
    '3': 'forms_count',
    '4': 'departure_spec',
    '5': 'total_goods',
    '6': 'total_places',
    '7': 'reference_number',
    '8': 'receiver',
    '9': 'fin_responsible',
    '11': 'trade_country',
    '12': 'total_customs_value',
    '14': 'declarant_company',
    '15': 'country_departure',
    '16': 'country_origin',
    '17': 'country_destination',
    '18': 'transport_at_departure',
    '19': 'containers',
    '20': 'delivery_terms',
    '21': 'transport_at_border',
    '22': 'invoice_amount',
    '23': 'currency_rate',
    '24': 'deal_character',
    '25': 'transport_mode_border',
    '26': 'transport_mode_inside',
    '29': 'customs_office',
    '30': 'goods_location',
    '54': 'place_and_date',
    'C': 'service_notes',
    'D': 'completion_info',
}


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_item_edit(request, declaration_id, item_id=None):
    declaration = get_object_or_404(Declaration, id=declaration_id)

    if not (request.user.is_superuser or request.user.is_staff or
            declaration.declarant == request.user or
            declaration.access_users.filter(id=request.user.id).exists()):
        return redirect('dashboard')

    item = get_object_or_404(DeclarationItem, id=item_id, declaration=declaration) if item_id else None

    if request.method == 'POST':
        form = DeclarationItemForm(request.POST, instance=item)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.declaration = declaration
            if not obj.item_number:
                obj.item_number = declaration.items.count() + 1
            obj.save()
            declaration.total_goods = declaration.items.count()
            declaration.save(update_fields=['total_goods'])
            flash_messages.success(request, 'Товар сохранён.')
            return redirect('declaration_detail', declaration_id=declaration.id)
    else:
        form = DeclarationItemForm(instance=item)
        if not item:
            form.initial['item_number'] = declaration.items.count() + 1

    return render(request, 'crm/declaration_item_form.html', {
        'form': form,
        'declaration': declaration,
        'item': item,
    })


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
@require_POST
def declaration_item_field_update(request, declaration_id, item_id):
    """Сохранение одной/нескольких граф товара из модального окна бланка ДТ."""
    from django.db import models as django_models

    declaration = get_object_or_404(Declaration, id=declaration_id)
    if not (request.user.is_superuser or request.user.is_staff or
            declaration.declarant == request.user or
            declaration.access_users.filter(id=request.user.id).exists() or
            (declaration.deal and declaration.deal.responsible == request.user)):
        return JsonResponse({'success': False, 'error': 'Нет доступа'}, status=403)

    item = get_object_or_404(DeclarationItem, id=item_id, declaration=declaration)

    try:
        changes = json.loads(request.POST.get('changes') or '{}')
    except (ValueError, TypeError):
        return JsonResponse({'success': False, 'error': 'Некорректный формат данных'}, status=400)
    if not isinstance(changes, dict):
        return JsonResponse({'success': False, 'error': 'Некорректный формат данных'}, status=400)
    if not changes and request.POST.get('field'):
        changes = {request.POST['field']: request.POST.get('value', '')}

    allowed = {v for v in ITEM_GRAPH_FIELD_MAP.values() if v} | {'quantity', 'unit'}
    changes = {k: v for k, v in changes.items() if k in allowed}
    if not changes:
        return JsonResponse({'success': False, 'error': 'Неизвестная графа товара'}, status=400)

    model_fields = {
        f.name: f for f in DeclarationItem._meta.fields
        if f.name not in ('id', 'declaration')
    }
    data = {}
    for name in model_fields:
        value = getattr(item, name)
        data[name] = '' if value is None else str(value)
    for name, value in changes.items():
        f = model_fields[name]
        value = '' if value is None else str(value).strip()
        if value == '' and isinstance(f, (django_models.DecimalField, django_models.PositiveIntegerField)):
            value = '0'
        data[name] = value

    form = DeclarationItemForm(data, instance=item)
    if not form.is_valid():
        return JsonResponse({'success': False, 'errors': form.errors}, status=400)

    obj = form.save(commit=False)
    obj.save(update_fields=list(changes.keys()))
    return JsonResponse({
        'success': True,
        'item_id': obj.id,
        'item_number': obj.item_number,
        'values': {k: '' if getattr(obj, k) is None else str(getattr(obj, k)) for k in changes},
    })


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
@require_POST
def api_declaration_items_reorder(request, declaration_id):
    """Сохранение порядка товаров после drag-and-drop в окне списка товаров."""
    from django.db import transaction

    declaration = get_object_or_404(Declaration, id=declaration_id)
    if not (request.user.is_superuser or request.user.is_staff or
            declaration.declarant == request.user or
            declaration.access_users.filter(id=request.user.id).exists() or
            (declaration.deal and declaration.deal.responsible == request.user)):
        return JsonResponse({'success': False, 'error': 'Нет доступа'}, status=403)

    try:
        order = json.loads(request.POST.get('order') or '[]')
    except (ValueError, TypeError):
        return JsonResponse({'success': False, 'error': 'Некорректный формат данных'}, status=400)
    if not isinstance(order, list) or not all(isinstance(x, int) for x in order):
        return JsonResponse({'success': False, 'error': 'Некорректный список товаров'}, status=400)

    items = {obj.id: obj for obj in declaration.items.all()}
    if len(order) != len(items) or set(order) != set(items):
        return JsonResponse({'success': False, 'error': 'Список товаров не совпадает с декларацией'}, status=400)

    with transaction.atomic():
        for number, item_id in enumerate(order, 1):
            DeclarationItem.objects.filter(id=item_id, declaration=declaration).update(item_number=number)
    return JsonResponse({'success': True, 'order': order})


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_item_delete(request, declaration_id, item_id):
    declaration = get_object_or_404(Declaration, id=declaration_id)
    item = get_object_or_404(DeclarationItem, id=item_id, declaration=declaration)

    if not (request.user.is_superuser or request.user.is_staff or
            declaration.declarant == request.user or
            declaration.access_users.filter(id=request.user.id).exists()):
        return redirect('dashboard')

    item.delete()
    declaration.total_goods = declaration.items.count()
    declaration.save(update_fields=['total_goods'])
    flash_messages.success(request, 'Товар удалён.')
    return redirect('declaration_detail', declaration_id=declaration.id)


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_transfer(request, declaration_id):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied

    declaration = get_object_or_404(Declaration, id=declaration_id)

    if request.method == 'POST':
        new_declarant_id = request.POST.get('new_declarant')
        if new_declarant_id:
            new_declarant = get_object_or_404(User, id=new_declarant_id)
            if declaration.declarant:
                declaration.access_users.add(declaration.declarant)
            declaration.declarant = new_declarant
            declaration.access_users.add(new_declarant)
            declaration.save()
            flash_messages.success(request, f'Декларация передана пользователю {new_declarant.username}.')
            return redirect('declaration_detail', declaration_id=declaration.id)

    users = User.objects.filter(is_active=True).exclude(id=declaration.declarant_id).order_by('username')
    return render(request, 'crm/declaration_transfer.html', {
        'declaration': declaration,
        'users': users,
    })


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_delete(request, declaration_id):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied

    declaration = get_object_or_404(Declaration, id=declaration_id)
    if request.method == 'POST':
        declaration.delete()
        flash_messages.success(request, 'Декларация удалена.')
        return redirect('declaration_list')

    return render(request, 'crm/declaration_delete.html', {'declaration': declaration})

# ============================================================
#  ДОКУМЕНТЫ ДЕКЛАРАЦИИ (ГРАФА 44)
# ============================================================

def _can_access_declaration(user, declaration):
    return bool(user.is_superuser or user.is_staff or
                declaration.declarant == user or
                declaration.access_users.filter(id=user.id).exists() or
                (declaration.deal and declaration.deal.responsible == user))


def _graph_attachment_payload(att):
    return {
        'id': att.id,
        'graph_code': att.graph_code,
        'name': att.filename,
        'url': att.file.url,
        'is_image': att.is_image,
        'created_at': timezone.localtime(att.created_at).strftime('%d.%m.%Y %H:%M') if att.created_at else '',
    }




def _default_explanation(graph_code):
    from declarations.graph_explanations_defaults import GRAPH_HINTS, compose_explanation_text
    hint = GRAPH_HINTS.get(str(graph_code).strip().upper())
    if not hint:
        return {'title': '', 'text': ''}
    return {
        'title': hint.get('title') or '',
        'text': compose_explanation_text(hint),
    }


def _explanation_payload(graph_code, explanation=None):
    graph_code = str(graph_code).strip().upper()[:10]
    if explanation is None:
        explanation = DeclarationGraphExplanation.objects.filter(graph_code=graph_code).first()
    attachments = DeclarationGraphAttachment.objects.filter(
        explanation__graph_code=graph_code
    ).select_related('explanation').order_by('created_at', 'id')
    default = _default_explanation(graph_code)
    title = (explanation.title if explanation and explanation.title else '') or default['title'] or DECLARATION_GRAPH_NAMES.get(graph_code, 'Графа ' + graph_code)
    text = (explanation.text if explanation and explanation.text else '') or default['text']
    return {
        'graph_code': graph_code,
        'name': DECLARATION_GRAPH_NAMES.get(graph_code, 'Графа ' + graph_code),
        'title': title,
        'text': text,
        'updated_at': timezone.localtime(explanation.updated_at).strftime('%d.%m.%Y %H:%M') if explanation and explanation.updated_at else '',
        'attachments': [_graph_attachment_payload(att) for att in attachments],
    }


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_graph_explanations_settings(request):
    """Настроечная форма общих пояснений к графам ДТ и вложений к ним."""
    codes = _sorted_graph_codes()
    explanations = {
        e.graph_code: e for e in DeclarationGraphExplanation.objects.all()
    }
    att_counts = {
        row['graph_code']: row['cnt']
        for row in DeclarationGraphAttachment.objects.filter(explanation__isnull=False)
        .values('graph_code').annotate(cnt=Count('id'))
    }

    if request.method == 'POST' and request.POST.get('action') == 'save_text':
        code = str(request.POST.get('graph_code') or '').strip().upper()[:10]
        if code:
            expl, _ = DeclarationGraphExplanation.objects.get_or_create(graph_code=code)
            expl.title = (request.POST.get('title') or '')[:200]
            expl.text = request.POST.get('text') or ''
            expl.updated_by = request.user
            expl.save()
            flash_messages.success(request, f'Пояснение к графе {code} сохранено.')
            return redirect(f"{reverse('declaration_graph_explanations_settings')}?graph={quote(code)}")

    graphs_data = {
        code: _explanation_payload(code, explanations.get(code))
        for code in codes
    }
    selected = str(request.GET.get('graph') or request.POST.get('graph_code') or '').strip().upper()[:10]
    if selected not in graphs_data:
        selected = codes[0] if codes else '1'

    return render(request, 'crm/declaration_graph_explanations_settings.html', {
        'graphs': [
            {
                'code': code,
                'name': graphs_data[code]['name'],
                'has_text': bool(graphs_data[code]['text']),
                'attachment_count': att_counts.get(code, 0),
            }
            for code in codes
        ],
        'selected_code': selected,
        'explanations_json': json.dumps(graphs_data, ensure_ascii=False).replace('<', '\\u003c'),
    })


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_graph_explanation_api(request, graph_code):
    """Чтение/редактирование пояснения и загрузка картинок/файлов к графе."""
    code = str(graph_code).strip().upper()[:10]
    if not code:
        return JsonResponse({'status': 'error', 'message': 'Не указана графа'}, status=400)

    expl = DeclarationGraphExplanation.objects.filter(graph_code=code).first()
    if request.method == 'POST':
        data = request.POST
        if request.content_type == 'application/json':
            try:
                data = json.loads(request.body or b'{}')
            except (json.JSONDecodeError, TypeError):
                data = {}
        if 'text' in data or 'title' in data:
            expl, _ = DeclarationGraphExplanation.objects.get_or_create(graph_code=code)
            expl.title = str(data.get('title') or '')[:200]
            expl.text = str(data.get('text') or '')
            expl.updated_by = request.user
            expl.save()

        files = request.FILES.getlist('files') or request.FILES.getlist('file')
        if files:
            if expl is None:
                expl, _ = DeclarationGraphExplanation.objects.get_or_create(graph_code=code)
            for f in files[:20]:
                DeclarationGraphAttachment.objects.create(
                    explanation=expl,
                    graph_code=code,
                    file=f,
                    original_name=(getattr(f, 'name', '') or '')[:255],
                    content_type=(getattr(f, 'content_type', '') or '')[:100],
                    uploaded_by=request.user,
                )
        return JsonResponse({'status': 'ok', **_explanation_payload(code, expl)})

    return JsonResponse({'status': 'ok', **_explanation_payload(code, expl)})


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
@require_POST
def declaration_graph_explanation_attachment_delete(request, attachment_id):
    att = get_object_or_404(
        DeclarationGraphAttachment, id=attachment_id, explanation__isnull=False
    )
    graph_code = att.graph_code
    att.file.delete(save=False)
    att.delete()
    return JsonResponse({'status': 'ok', 'graph_code': graph_code})


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_graph_attachments(request, declaration_id, graph_code):
    declaration = get_object_or_404(Declaration, id=declaration_id)
    if not _can_access_declaration(request.user, declaration):
        return JsonResponse({'status': 'error', 'message': 'Нет доступа'}, status=403)

    graph_code = str(graph_code).strip().upper()[:10]
    if not graph_code:
        return JsonResponse({'status': 'error', 'message': 'Не указана графа'}, status=400)

    if request.method == 'POST':
        files = request.FILES.getlist('files') or request.FILES.getlist('file')
        if not files:
            return JsonResponse({'status': 'error', 'message': 'Файлы не выбраны'}, status=400)
        created = []
        for f in files[:20]:
            att = DeclarationGraphAttachment.objects.create(
                declaration=declaration,
                graph_code=graph_code,
                file=f,
                original_name=(getattr(f, 'name', '') or '')[:255],
                content_type=(getattr(f, 'content_type', '') or '')[:100],
                uploaded_by=request.user,
            )
            created.append(_graph_attachment_payload(att))
        return JsonResponse({'status': 'ok', 'items': created})

    items = [
        _graph_attachment_payload(att)
        for att in declaration.graph_attachments.filter(graph_code=graph_code).order_by('created_at', 'id')
    ]
    return JsonResponse({'status': 'ok', 'items': items})


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
@require_POST
def declaration_graph_attachment_delete(request, declaration_id, attachment_id):
    declaration = get_object_or_404(Declaration, id=declaration_id)
    if not _can_access_declaration(request.user, declaration):
        return JsonResponse({'status': 'error', 'message': 'Нет доступа'}, status=403)
    att = get_object_or_404(DeclarationGraphAttachment, id=attachment_id, declaration=declaration)
    att.file.delete(save=False)
    att.delete()
    return JsonResponse({'status': 'ok'})


@login_required
@require_POST
def declaration_blank_scale_save(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    raw = (request.POST.get('scale') or '').strip()
    try:
        scale = int(raw)
    except ValueError:
        return JsonResponse({'status': 'error', 'message': 'Некорректный масштаб'}, status=400)
    if scale != 0 and (scale < 40 or scale > 200):
        return JsonResponse({'status': 'error', 'message': 'Масштаб должен быть 40-200% или 0 (авто)'}, status=400)
    profile.declaration_blank_scale = scale
    profile.save(update_fields=['declaration_blank_scale'])
    return JsonResponse({'status': 'ok', 'scale': scale})


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_documents(request, declaration_id):
    declaration = get_object_or_404(Declaration, id=declaration_id)

    if not (request.user.is_superuser or request.user.is_staff or
            declaration.declarant == request.user or
            declaration.access_users.filter(id=request.user.id).exists()):
        return redirect('dashboard')

    documents = declaration.documents.select_related('related_item').order_by('id')

    if request.method == 'POST':
        form = DeclarationDocumentForm(request.POST, request.FILES)
        if form.is_valid():
            doc = form.save(commit=False)
            doc.declaration = declaration
            doc.save()
            flash_messages.success(request, 'Документ добавлен.')
            return redirect('declaration_documents', declaration_id=declaration.id)
        else:
            flash_messages.error(request, 'Ошибка при добавлении документа.')
    else:
        form = DeclarationDocumentForm()

    return render(request, 'crm/declaration_documents.html', {
        'declaration': declaration,
        'documents': documents,
        'form': form,
        'items': declaration.items.all().order_by('item_number'),
    })


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_document_delete(request, declaration_id, doc_id):
    declaration = get_object_or_404(Declaration, id=declaration_id)
    doc = get_object_or_404(DeclarationDocument, id=doc_id, declaration=declaration)

    if not (request.user.is_superuser or request.user.is_staff or
            declaration.declarant == request.user or
            declaration.access_users.filter(id=request.user.id).exists()):
        return redirect('dashboard')

    doc.delete()
    flash_messages.success(request, 'Документ удалён.')
    return redirect('declaration_documents', declaration_id=declaration.id)


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_document_edit(request, declaration_id, doc_id):
    declaration = get_object_or_404(Declaration, id=declaration_id)
    doc = get_object_or_404(DeclarationDocument, id=doc_id, declaration=declaration)

    if not (request.user.is_superuser or request.user.is_staff or
            declaration.declarant == request.user or
            declaration.access_users.filter(id=request.user.id).exists()):
        return redirect('dashboard')

    if request.method == 'POST':
        form = DeclarationDocumentForm(request.POST, request.FILES, instance=doc)
        if form.is_valid():
            form.save()
            flash_messages.success(request, 'Документ обновлён.')
            return redirect('declaration_documents', declaration_id=declaration.id)
    else:
        form = DeclarationDocumentForm(instance=doc)

    return render(request, 'crm/declaration_document_form.html', {
        'declaration': declaration,
        'doc': doc,
        'form': form,
    })


@login_required
def api_company_details(request, company_id):
    company = get_object_or_404(Company, id=company_id)
    return JsonResponse({
        'id': company.id,
        'name': company.name,
        'short_name': company.short_name,
        'inn': company.inn,
        'kpp': company.kpp,
        'ogrn': company.ogrn,
        'legal_address': company.legal_address,
        'email': company.email,
        'phone': company.phone,
        'website': company.website,
        'bank_name': company.bank_name,
        'bank_account': company.bank_account,
        'bank_corr': company.bank_corr,
        'bank_bik': company.bank_bik,
        'authorized_person': company.authorized_person,
        'authorized_position': company.authorized_position,
    })

@login_required
def delete_document(request, doc_id):
    if request.method != 'POST':
        return JsonResponse({'status': 'error'}, status=405)
    
    doc = get_object_or_404(Document, id=doc_id)
    deal_id = doc.deal.id
    
    if not request.user.is_superuser and doc.deal.responsible != request.user:
        return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)
        
    doc.delete()
    flash_messages.success(request, 'Документ удален.')
    return JsonResponse({'status': 'success'})


def _can_view_deal_documents(user, deal):
    return (
        user.is_superuser
        or deal.responsible == user
        or deal.tasks.filter(assigned_to=user).exists()
    )


def _serve_document(request, doc_id, as_attachment=False):
    doc = get_object_or_404(Document, id=doc_id)
    if not _can_view_deal_documents(request.user, doc.deal):
        return HttpResponse('Нет доступа к документу', status=403)
    try:
        data = ydisk.read_document_bytes(doc)
    except Exception as exc:
        return HttpResponse(f'Не удалось получить файл с Яндекс.Диска: {exc}', status=502)
    if data is None:
        return HttpResponse('Файл не найден ни в CRM, ни на Яндекс.Диске', status=404)
    filename = ydisk.document_filename(doc)
    response = HttpResponse(data, content_type=ydisk.document_content_type(doc))
    disposition = 'attachment' if as_attachment else 'inline'
    response['Content-Disposition'] = f"{disposition}; filename*=UTF-8''{quote(filename)}"
    return response


@login_required
def view_document(request, doc_id):
    """Открыть документ в браузере (локальная копия или Яндекс.Диск)."""
    return _serve_document(request, doc_id, as_attachment=False)


@login_required
def download_document(request, doc_id):
    """Скачать документ (локальная копия или Яндекс.Диск)."""
    return _serve_document(request, doc_id, as_attachment=True)


@login_required
@require_POST
def sync_document_to_disk(request, doc_id):
    """Повторно загрузить документ на Яндекс.Диск."""
    doc = get_object_or_404(Document, id=doc_id)
    if not _can_view_deal_documents(request.user, doc.deal):
        return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)
    result = ydisk.sync_document(doc, force=True)
    doc.refresh_from_db()
    if result['status'] in ('uploaded', 'already'):
        flash_messages.success(request, 'Документ загружен на Яндекс.Диск.')
        return JsonResponse({'status': 'success', 'yandex_web_url': ydisk.disk_web_url(doc.yandex_path)})
    msg = result.get('error') or (
        'Яндекс.Диск не настроен' if result['status'] == 'disabled'
        else 'Локальный файл отсутствует'
    )
    flash_messages.error(request, f'Не удалось загрузить на Яндекс.Диск: {msg}')
    return JsonResponse({'status': 'error', 'message': msg}, status=502)


@login_required
def add_attachment_to_checklist(request, message_id):
    if request.method != 'POST':
        return JsonResponse({'status': 'error'}, status=405)
    try:
        data = json.loads(request.body)
        attach_url = data.get('url')
        attach_name = data.get('name')
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({'status': 'error'}, status=400)

    msg = get_object_or_404(Message, id=message_id)
    
    if not request.user.is_superuser and msg.deal.responsible != request.user:
        return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)

    # Создаем документ в сделке
    # Нам нужно скопировать файл из media/email_attachments в media/deals/{index}/
    
    filename = attach_url.split('/')[-1]
    src_path = os.path.join(settings.MEDIA_ROOT, 'email_attachments', filename)
    
    deal_dir = os.path.join(settings.MEDIA_ROOT, 'deals', msg.deal.index)
    os.makedirs(deal_dir, exist_ok=True)
    dst_path = os.path.join(deal_dir, filename)
    
    if os.path.exists(src_path):
        shutil.copy2(src_path, dst_path)
        
        # Создаем запись в Document
        Document.objects.create(
            deal=msg.deal,
            file=f"deals/{msg.deal.index}/{filename}",
            doc_type="Из переписки",
            uploaded_by=request.user
        )
        return JsonResponse({'status': 'success'})
    else:
        return JsonResponse({'status': 'error', 'message': 'Файл не найден на сервере'}, status=404)

# ============================================================
#  ЛОГИКА НАЗНАЧЕНИЯ КТС, ЕСЛИ ДТ ВЫПУСК 12
# ============================================================

@login_required
def deal_kts_check(request, deal_id):
    """Проверка необходимости КТС и создание новой сделки/задачи."""
    deal = get_object_or_404(Deal, id=deal_id)
    
    if request.method != 'POST':
        return redirect('deal_detail', deal_id=deal.id)

    if not request.user.is_superuser and deal.responsible != request.user:
        flash_messages.error(request, 'Нет прав для этого действия.')
        return redirect('deal_detail', deal_id=deal.id)

    settings_obj, _ = GlobalSettings.objects.get_or_create(id=1)
    kts_limit = float(settings_obj.kts_limit or 0)
    deal_amount = float(deal.amount or 0)

    if deal_amount > kts_limit:
        # 1. Проверяем, не создана ли уже сделка по КТС для этой сделки
        existing_kts = Deal.objects.filter(
            company=deal.company, 
            work_type='KTS', 
            title__icontains=deal.index
        ).exists()
        
        if existing_kts:
            flash_messages.warning(request, 'Сделка по КТС для этого клиента уже существует.')
            return redirect('deal_detail', deal_id=deal.id)

        # 2. Создаем новую сделку по КТС
        first_stage = PipelineStage.objects.filter(is_active=True, work_type='KTS').order_by('order').first()
        new_deal = Deal.objects.create(
            title=f"КТС по сделке {deal.index}",
            company=deal.company,
            work_type='KTS',
            amount=deal_amount,
            responsible=deal.responsible,
            stage_ref=first_stage,
        )
        
        # 3. Ставим задачу в новую сделку
        Task.objects.create(
            deal=new_deal,
            description=f"Сделать КТС (Сумма сделки: {deal_amount} ₽)",
            due_date=timezone.now() + datetime.timedelta(days=3),
            assigned_to=deal.responsible,
            assigned_by=request.user,
        )
        
        # 4. Ставим задачу в текущую сделку (для контроля)
        Task.objects.create(
            deal=deal,
            description=f"Проконтролировать создание КТС (Новая сделка: {new_deal.index})",
            due_date=timezone.now() + datetime.timedelta(days=1),
            assigned_to=deal.responsible,
            assigned_by=request.user,
        )

        flash_messages.success(request, f'Сумма {deal_amount} ₽ превышает лимит КТС ({kts_limit} ₽). Создана новая сделка {new_deal.index} и задачи.')
        return redirect('deal_detail', deal_id=new_deal.id) # Перекидываем сразу в новую сделку
    else:
        flash_messages.info(request, f'Сумма сделки {deal_amount} ₽ не превышает лимит КТС ({kts_limit} ₽). КТС не требуется.')
        return redirect('deal_detail', deal_id=deal.id)

# ============================================================
#  КНОПКА СОХРАНИТЬ В КАРТОЧКУ СДЕЛКИ, КОГДА МЕНЯЕШЬ НОМЕР ДТ
# ============================================================


@login_required
def deal_update_dt(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    if request.method == 'POST':
        dt_number = request.POST.get('dt_number', '').strip()
        if dt_number:
            deal.dt_number = dt_number
            deal.save(update_fields=['dt_number'])
            
            DealHistory.objects.create(
                deal=deal, user=request.user,
                field_name="Номер ДТ", old_value="—", new_value=dt_number,
            )
        return redirect('deal_detail', deal_id=deal.id)
    return redirect('deal_detail', deal_id=deal.id)

# ============================================================
#  КНОПКА СОХРАНИТЬ В КАРТОЧКУ СДЕЛКИ, КОГДА МЕНЯЕШЬ НОМЕР ДТ
# ============================================================

@login_required
def deal_close(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    if not request.user.is_superuser and deal.responsible != request.user:
        return redirect('dashboard')

    # Проверяем активные задачи
    active_tasks = deal.tasks.filter(is_completed=False)

    if request.method == 'POST':
        # Проверяем, не хочет ли пользователь принудительно закрыть задачи
        cancel_tasks = request.POST.get('cancel_tasks') == 'on'
        
        if active_tasks.exists() and not cancel_tasks:
            flash_messages.warning(request, 'У сделки есть незакрытые задачи. Поставьте галочку «Отменить задачи», чтобы закрыть сделку.')
            return redirect('deal_close', deal_id=deal.id)

        form = CloseDealForm(request.POST, instance=deal)
        if form.is_valid():
            closed_deal = form.save()
            
            # Если стоит галочка, отменяем все активные задачи
            if cancel_tasks and active_tasks.exists():
                active_tasks.update(is_completed=True, result="Отменена при закрытии сделки")
                flash_messages.info(request, f'Отменено задач: {active_tasks.count()}')
            
            # Автоматически ставим этап "Закрыта" или "Успешно реализовано"
            try:
                closed_stage = PipelineStage.objects.filter(name__icontains="Закрыт").first()
                if not closed_stage:
                    closed_stage = PipelineStage.objects.filter(name__icontains="Реализован").first()
                
                if closed_stage:
                    closed_deal.stage_ref = closed_stage
                    closed_deal.save(update_fields=['stage_ref'])
            except Exception:
                pass

            # Записываем в историю
            DealHistory.objects.create(
                deal=closed_deal, user=request.user,
                field_name="Статус", old_value="В работе", new_value=closed_deal.get_closing_status_display(),
            )

            if closed_deal.closing_reason:
                DealHistory.objects.create(
                    deal=closed_deal, user=request.user,
                    field_name="Причина", old_value="—", new_value=closed_deal.closing_reason,
                )

            flash_messages.success(request, 'Сделка закрыта.')
            return redirect('deal_detail', deal_id=deal.id)
    else:
        form = CloseDealForm(instance=deal)

    return render(request, 'crm/deal_close.html', {
        'deal': deal,
        'form': form,
        'active_tasks': active_tasks,
    })

# ============================================================
#  ПЕРЕДВИГАТЕЛЬ ПО ВОРОНКЕ
# ============================================================

@login_required
def api_advance_stage(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error'}, status=405)
    try:
        data = json.loads(request.body)
        deal_id = data.get('deal_id')
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({'status': 'error'}, status=400)

    deal = get_object_or_404(Deal, id=deal_id)
    
    total = deal.checklist.count()
    received = deal.checklist.filter(is_received=True).count()
    
    if total > 0 and total == received:
        current_stage = deal.stage_ref
        if current_stage:
            # Ищем следующий этап строго по порядку и типу работы
            next_stage = PipelineStage.objects.filter(
                is_active=True, 
                order__gt=current_stage.order,
                work_type=deal.work_type
            ).order_by('order').first()
            
            if next_stage:
                deal.stage_ref = next_stage
                deal.save(update_fields=['stage_ref'])
                
                DealHistory.objects.create(
                    deal=deal, user=request.user,
                    field_name="Этап",
                    old_value=current_stage.name,
                    new_value=next_stage.name,
                )
                return JsonResponse({
                    'status': 'success', 
                    'message': f'Сделка переведена на этап: {next_stage.name}'
                })
            else:
                return JsonResponse({
                    'status': 'error', 
                    'message': f'Следующий этап не найден. Текущий: {current_stage.name} (order: {current_stage.order}, type: {deal.work_type})'
                })
        else:
            return JsonResponse({'status': 'error', 'message': 'У сделки нет текущего этапа'})
    
    return JsonResponse({'status': 'ignored', 'message': 'Не все документы собраны'})

# ============================================================
#  УДАЛЕНИЕ СЧЕТОВ
# ============================================================

@login_required
def invoice_registry_delete(request, invoice_id):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied
    invoice = get_object_or_404(BrokerInvoice, id=invoice_id)
    invoice.delete()
    flash_messages.success(request, 'Счёт удален.')
    return redirect(f"{reverse('deal_registry')}?tab=invoices")

# ============================================================
#  ВЫСТАВЛЕНИЕ СЧЁТА ИЗ СДЕЛКИ И ИЗ РЕЕСТРА БУХГАЛТЕРА
# ============================================================

@login_required
def deal_add_invoice(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    
    # Проверка прав (можно расширить под ваши группы)
    if not (request.user.is_superuser or request.user.is_staff):
        flash_messages.error(request, 'У вас нет прав для выставления счетов.')
        return redirect('deal_detail', deal_id=deal.id)

    if request.method == 'POST':
        form = BrokerInvoiceForm(request.POST, request.FILES)
        if form.is_valid():
            invoice = form.save(commit=False)
            invoice.deal = deal # Привязываем к сделке
            if not invoice.company:
                invoice.company = deal.company
            invoice.broker, invoice.contract = resolve_invoice_broker_and_contract(
                deal=deal,
                company=invoice.company,
                broker_id=invoice.broker_id,
                contract_id=invoice.contract_id,
            )
            if not invoice.broker:
                form.add_error('broker', 'Не удалось определить брокера. Выберите брокера или договор с брокером.')
            else:
                if not invoice.invoice_number:
                    invoice.invoice_number = next_broker_invoice_number(invoice.broker) or "1"
                invoice.save()
                invoice.sync_deals()
                flash_messages.success(request, f'Счёт №{invoice.invoice_number} успешно выставлен!')
                return redirect('deal_detail', deal_id=deal.id)
    else:
        # Предзаполняем форму сделкой, компанией, брокером и договором
        broker, contract = resolve_invoice_broker_and_contract(deal=deal)
        form = BrokerInvoiceForm(initial={
            'deal': deal,
            'company': deal.company,
            'amount': deal.amount,
            'broker': broker,
            'contract': contract,
            'invoice_number': next_broker_invoice_number(broker),
            'invoice_date': timezone.now().strftime('%Y-%m-%d'),
        })

    return render(request, 'crm/deal_add_invoice.html', {
        'deal': deal,
        'form': form,
    })

# ============================================================
#  ДОБАВЛЕНИЕ НОВОГО СОТРУДНИКА
# ============================================================

from django.contrib.auth.forms import UserCreationForm

@login_required
def hr_create_employee(request):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            if not hasattr(user, 'profile'):
                from core.models import UserProfile
                UserProfile.objects.create(user=user)
            
            flash_messages.success(request, f'Сотрудник {user.username} создан. Теперь назначьте ему должность.')
            return redirect(f"{reverse('hr_management')}?tab=employees")
    else:
        form = UserCreationForm()

    return render(request, 'crm/registry_form.html', {
        'form': form, 
        'title': 'Добавить нового сотрудника', 
        'back_url': f"{reverse('hr_management')}?tab=employees"
    })

# ============================================================
#  ПЕРЕКЛЮЧАТЕЛЬ ЧЕК-ЛИСТА В СДЕЛКАХ
# ============================================================

@login_required
def switch_checklist_type(request, deal_id, op_type):
    deal = get_object_or_404(Deal, id=deal_id)
    if op_type not in ['import', 'export']:
        return redirect('deal_detail', deal_id=deal.id)
    
    # Сохраняем выбор в базу
    deal.checklist_type = op_type
    deal.save(update_fields=['checklist_type'])
    
    return redirect(f"{reverse('deal_detail', args=[deal.id])}?op={op_type}")

# ============================================================
#  ЧЕК-ЛИСТ ПЕРЕД ПОДАЧЕЙ
# ============================================================

@login_required
def declaration_check_start(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)

    # Вопросы самопроверки — из ChecklistQuestion (block__section='sec3')
    questions = ChecklistQuestion.objects.filter(block__section='sec3').order_by('order', 'id')
    if not questions.exists():
        flash_messages.error(request, 'Вопросы для проверки не найдены.')
        return redirect('deal_detail', deal_id=deal.id)

    first_q = questions.first()
    first_question_id = first_q.ext_id or first_q.id
    request.session[f'check_{deal.id}_current'] = first_question_id
    return redirect('declaration_check_step', deal_id=deal.id, question_id=first_question_id)


@login_required
def declaration_check_step(request, deal_id, question_id):
    deal = get_object_or_404(Deal, id=deal_id)

    # Вопросы из ChecklistQuestion (sec3)
    questions = ChecklistQuestion.objects.filter(block__section='sec3').order_by('order', 'id')
    questions_by_ext = {q.ext_id: q for q in questions if q.ext_id}
    questions_by_id = {q.id: q for q in questions}

    question = questions_by_ext.get(str(question_id)) or questions_by_id.get(question_id)
    if not question:
        flash_messages.error(request, f'Вопрос {question_id} не найден.')
        return redirect('deal_detail', deal_id=deal.id)

    if request.method == 'POST':
        answer_label = request.POST.get('answer')

        selected_answer = question.answers.filter(label=answer_label).first()
        if not selected_answer:
            flash_messages.error(request, 'Выберите вариант ответа.')
            return redirect('declaration_check_step', deal_id=deal.id, question_id=question_id)

        # Сохраняем результат в сессию
        results = request.session.get(f'check_{deal.id}_results', {})
        results[question.text] = answer_label
        request.session[f'check_{deal.id}_results'] = results

        ans_type = selected_answer.type
        next_id = selected_answer.next_id

        if ans_type == 'stop':
            report = DeclarationCheckReport.objects.create(
                deal=deal,
                user=request.user,
                data=results,
                is_success=False,
            )
            if f'check_{deal.id}_results' in request.session:
                del request.session[f'check_{deal.id}_results']
            if f'check_{deal.id}_current' in request.session:
                del request.session[f'check_{deal.id}_current']

            return render(request, 'crm/declaration_check_error.html', {
                'deal': deal,
                'question': question,
                'message': selected_answer.message or 'Проверка остановлена.',
                'report_id': report.id,
            })

        elif next_id == 'retry':
            return redirect('declaration_check_step', deal_id=deal.id, question_id=question_id)

        elif next_id:
            if next_id in questions_by_ext or next_id in questions_by_id:
                return redirect('declaration_check_step', deal_id=deal.id, question_id=next_id)
            else:
                # Если вопроса с таким ID нет — конец (можно сохранить отчёт / показать финиш)
                pass

    return render(request, 'crm/declaration_check_step.html', {
        'deal': deal,
        'question': question,
    })

@login_required
def declaration_check_view(request, report_id):
    report = get_object_or_404(DeclarationCheckReport, id=report_id)
    return render(request, 'crm/declaration_check_report.html', {
        'report': report,
    })

# ============================================================
#  ЖУРНАЛ САМОПРОВЕРКИ
# ============================================================

@login_required
def check_reports_log(request):
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied

    # Получаем все отчеты, кроме успешных (только ошибки)
    reports_qs = DeclarationCheckReport.objects.select_related('deal', 'user').all()

    # Фильтрация по сделке
    deal_index = request.GET.get('deal_index')
    if deal_index:
        reports_qs = reports_qs.filter(deal__index__icontains=deal_index)

    # Фильтрация по статусу (успешно/ошибки)
    status = request.GET.get('status')
    if status == 'success':
        reports_qs = reports_qs.filter(is_success=True)
    elif status == 'fail':
        reports_qs = reports_qs.filter(is_success=False)

    # Фильтрация по дате
    date_from = request.GET.get('date_from')
    if date_from:
        reports_qs = reports_qs.filter(created_at__date__gte=date_from)
    date_to = request.GET.get('date_to')
    if date_to:
        reports_qs = reports_qs.filter(created_at__date__lte=date_to)

    reports_qs = reports_qs.order_by('-created_at')

    # Статистика
    total_reports = reports_qs.count()
    successful = reports_qs.filter(is_success=True).count()
    failed = reports_qs.filter(is_success=False).count()
    success_percent = int((successful / total_reports * 100)) if total_reports > 0 else 0

    return render(request, 'crm/check_reports_log.html', {
        'reports': reports_qs[:200], # Ограничиваем вывод
        'total_reports': total_reports,
        'successful': successful,
        'failed': failed,
        'success_percent': success_percent,
        'search_deal': deal_index,
        'status_filter': status,
        'date_from': date_from,
        'date_to': date_to,
    })

# ============================================================
#  ЗАДАЧИ ОБЩИЕ ПО РАБОТНИКУ
# ============================================================

@login_required
def my_tasks(request):
    today = timezone.now().date()
    tomorrow = today + datetime.timedelta(days=1)
    next_week = today + datetime.timedelta(days=7)

    # --- ЛОГИКА ВЫБОРА ЗАДАЧ ---
    # Если это руководитель и выбрал "все задачи"
    is_manager = request.user.is_superuser or request.user.is_staff
    show_all = is_manager and request.GET.get('show_all') == '1'
    
    if show_all:
        tasks_qs = Task.objects.filter(is_completed=False).select_related('deal', 'assigned_to', 'assigned_by')
    else:
        tasks_qs = Task.objects.filter(assigned_to=request.user, is_completed=False).select_related('deal', 'assigned_by')

    # --- Фильтр по вкладке ---
    tab = request.GET.get('tab', 'all')
    if tab == 'personal':
        tasks_qs = tasks_qs.filter(is_personal=True)
    elif tab == 'work':
        tasks_qs = tasks_qs.filter(is_personal=False)
    elif tab == 'today':
        tasks_qs = tasks_qs.filter(due_date__date=today)
    elif tab == 'overdue':
        tasks_qs = tasks_qs.filter(due_date__date__lt=today)
    project_id = request.GET.get('project')
    if project_id:
        tasks_qs = tasks_qs.filter(project_id=project_id)

    # --- Форма «+ Новая задача» ---
    if request.method == 'POST' and 'add_personal_task' in request.POST:
        form = TaskForm(request.POST)
        if form.is_valid():
            task = form.save(commit=False)
            task.assigned_by = request.user
            if not task.assigned_to:
                task.assigned_to = request.user
            task.deal = form.cleaned_data.get('deal')  # None → личная
            task.is_personal = task.deal is None
            task.save()
            flash_messages.success(request, 'Задача создана.')
            return redirect('my_tasks')
    else:
        form = TaskForm(initial={'assigned_to': request.user.id})

    # Фильтр по сотруднику (для руководителя)
    assigned_to_id = request.GET.get('assigned_to')
    if show_all and assigned_to_id:
        tasks_qs = tasks_qs.filter(assigned_to_id=assigned_to_id)

    tasks_qs = tasks_qs.order_by('due_date')

        # Разделяем на группы (если не выбран режим "Все время")
    if request.GET.get('all_time') == '1':
        # Показываем все задачи в одной группе
        overdue = tasks_qs.filter(due_date__date__lt=today)
        today_tasks = tasks_qs.filter(due_date__date=today)
        tomorrow_tasks = tasks_qs.filter(due_date__date=tomorrow)
        week_tasks = tasks_qs.filter(due_date__date__gt=tomorrow)
        # Все остальные (будущие)
        future_tasks = tasks_qs.filter(due_date__date__gt=next_week) 
        # Объединяем в week_tasks для отображения
        week_tasks = week_tasks | future_tasks
    else:
        overdue = tasks_qs.filter(due_date__date__lt=today)
        today_tasks = tasks_qs.filter(due_date__date=today)
        tomorrow_tasks = tasks_qs.filter(due_date__date=tomorrow)
        week_tasks = tasks_qs.filter(due_date__date__gt=tomorrow, due_date__date__lte=next_week)

    # Закрепление вида (Список/Канбан) — в сессии
    view_type = request.GET.get('view')
    if view_type not in ('list', 'kanban'):
        view_type = request.session.get('my_tasks_view', 'list')
    else:
        request.session['my_tasks_view'] = view_type

    now = timezone.now()
    return render(request, 'crm/my_tasks.html', {
        'overdue': overdue,
        'today_tasks': today_tasks,
        'tomorrow_tasks': tomorrow_tasks,
        'week_tasks': week_tasks,
        'now': now,
        'soon_threshold': now + datetime.timedelta(minutes=30),
        'view_type': view_type,
        'total_count': tasks_qs.count(),
        'is_manager': is_manager,
        'show_all': show_all,
        'employees': User.objects.filter(is_active=True).order_by('first_name') if is_manager else None,
        'selected_employee': assigned_to_id,
        'form': form,
        'tab': tab,
    })

@login_required
def task_postpone(request, task_id):
    task = get_object_or_404(Task, id=task_id)
    
    # Проверка прав: либо исполнитель, либо админ
    if not (request.user.is_superuser or request.user.is_staff or task.assigned_to == request.user):
        return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)

    if request.method == 'POST':
        new_date = request.POST.get('new_date')
        if new_date:
            try:
                # Преобразуем строку в дату (ожидаем формат YYYY-MM-DD)
                from datetime import datetime
                parsed_date = datetime.strptime(new_date, '%Y-%m-%d')
                # Оставляем то же время, меняем только дату
                task.due_date = task.due_date.replace(year=parsed_date.year, month=parsed_date.month, day=parsed_date.day)
                task.save()
                flash_messages.success(request, 'Задача перенесена.')
            except ValueError:
                flash_messages.error(request, 'Неверный формат даты.')
        
    return redirect(request.META.get('HTTP_REFERER', 'my_tasks'))

@login_required
def task_edit(request, task_id):
    task = get_object_or_404(Task, id=task_id)
    # права: исполнитель, постановщик, суперпользователь, ответственный по сделке
    if not (request.user.is_superuser or request.user.is_staff
            or task.assigned_to == request.user
            or (task.assigned_by and task.assigned_by == request.user)
            or (task.deal and task.deal.responsible == request.user)):
        raise PermissionDenied

    if request.method == 'POST':
        form = TaskEditForm(request.POST, request.FILES, instance=task)
        if form.is_valid():
            form.save()
            flash_messages.success(request, 'Задача сохранена.')
            return redirect(request.META.get('HTTP_REFERER', 'my_tasks'))
    else:
        form = TaskEditForm(instance=task)

    return render(request, 'crm/task_edit.html', {'task': task, 'form': form})

# ============================================================
#  ФУНКЦИЯ СОХРАНЕНИЯ ДАННЫХ ДОКУМЕНТА (НАЗВАНИЕ, НОМЕР, ДАТА И СТАТУС) + ДОБАВИТЬ ДОКУМЕНТ И ВЫЛИТЬ В ЭКСЕЛЬ + ЗАЛИТЬ В ЦРМ
# ============================================================

@login_required
def update_checklist_item(request):
    if request.method == 'POST':
        item_id = request.POST.get('item_id')
        item = get_object_or_404(DocumentChecklistItem, id=item_id)
        
        # Проверка прав (как в toggle_checklist_item)
        if not request.user.is_superuser and item.deal.responsible != request.user:
            return JsonResponse({'status': 'error', 'message': 'Нет прав'}, status=403)
        
        # Обновляем поля
        if 'doc_number' in request.POST:
            item.doc_number = request.POST.get('doc_number')
        if 'doc_date' in request.POST:
            item.doc_date = request.POST.get('doc_date') or None
        if 'is_uploaded_to_fts' in request.POST:
            item.is_uploaded_to_fts = request.POST.get('is_uploaded_to_fts') == 'true'
        if 'missing_reason' in request.POST:
            item.missing_reason = request.POST.get('missing_reason')
            item.is_received = True # Если документа нет, считаем, что "галочка" стоит (чтобы не висел)
            
        item.save()
        return JsonResponse({'status': 'success'})
    return JsonResponse({'status': 'error'}, status=400)

@login_required
def add_checklist_item(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    
    if request.method == 'POST':
        name = request.POST.get('name')
        op_type = request.POST.get('operation_type', 'import')
        
        if name:
            DocumentChecklistItem.objects.create(
                deal=deal,
                name=name,
                operation_type=op_type,
                is_required=False, # Новый документ необязательный по умолчанию
                order=deal.checklist.count() + 1 # В конец списка
            )
            flash_messages.success(request, 'Документ добавлен в чек-лист.')
            
    return redirect('deal_detail', deal_id=deal.id)

@login_required
def export_checklist_excel(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    op_type = request.GET.get('op', deal.checklist_type)
    
    # Фильтруем документы по типу операции
    items = deal.checklist.filter(operation_type=op_type).order_by('order')
    
    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = f'attachment; filename="checklist_{deal.index}_{op_type}.csv"'
    
    writer = csv.writer(response, delimiter=';')
    writer.writerow(['Название документа', 'Номер', 'Дата', 'Получен', 'На ФТС'])
    
    for item in items:
        writer.writerow([
            item.name,
            item.doc_number or '',
            item.doc_date.strftime('%d.%m.%Y') if item.doc_date else '',
            'Да' if item.is_received else 'Нет',
            'Да' if item.is_uploaded_to_fts else 'Нет'
        ])
        
    return response

import csv
from io import TextIOWrapper

@login_required
def import_checklist_excel(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    op_type = request.POST.get('op_type', 'import')
    
    if request.method == 'POST' and request.FILES.get('excel_file'):
        excel_file = request.FILES['excel_file']
        
        # Читаем CSV (с учетом кодировки UTF-8 с BOM, которую использует Excel)
        try:
            decoded_file = TextIOWrapper(excel_file.file, encoding='utf-8-sig')
            reader = csv.reader(decoded_file, delimiter=';')
            next(reader) # Пропускаем заголовок
            
            count = 0
            for row in reader:
                if not row or len(row) < 1:
                    continue
                    
                name = row[0].strip()
                if not name:
                    continue
                    
                # Ищем существующий документ по названию в этой сделке
                item, created = DocumentChecklistItem.objects.get_or_create(
                    deal=deal,
                    name=name,
                    operation_type=op_type,
                    defaults={'is_required': False, 'order': deal.checklist.count() + 1}
                )
                
                # Обновляем данные, если они есть в файле
                if len(row) > 1: item.doc_number = row[1].strip()
                if len(row) > 2 and row[2].strip():
                    try:
                        from datetime import datetime
                        item.doc_date = datetime.strptime(row[2].strip(), '%d.%m.%Y').date()
                    except ValueError:
                        pass
                if len(row) > 3: item.is_received = row[3].strip().lower() in ['да', 'yes', '1', 'true']
                if len(row) > 4: item.is_uploaded_to_fts = row[4].strip().lower() in ['да', 'yes', '1', 'true']
                
                item.save()
                count += 1
                
            flash_messages.success(request, f'Успешно загружено/обновлено {count} документов.')
        except Exception as e:
            flash_messages.error(request, f'Ошибка при чтении файла: {e}')
            
    return redirect('deal_detail', deal_id=deal.id)

# ============================================================
#  РАСПОЗНАВАНИЕ ТЕКСТА OCR
# ============================================================

@login_required
def recognize_document(request, doc_id):
    if settings.TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Только POST'}, status=405)
    
    doc = get_object_or_404(Document, id=doc_id)
    
    if not doc.file:
        return JsonResponse({'status': 'error', 'message': 'Файл не найден'}, status=400)

    poppler_path = settings.POPPLER_PATH or None
    filename = ydisk.document_filename(doc)
    text = ""
    tmp_path = None

    try:
        data = ydisk.read_document_bytes(doc)
        if data is None:
            return JsonResponse({'status': 'error', 'message': 'Файл не найден'}, status=404)
        with tempfile.NamedTemporaryFile(suffix=os.path.splitext(filename)[1], delete=False) as tmp:
            tmp.write(data)
            tmp_path = tmp.name

        if tmp_path.lower().endswith('.pdf'):
            images = convert_from_path(tmp_path, poppler_path=poppler_path)
            for img in images:
                text += pytesseract.image_to_string(img, lang='rus+eng')
        else:
            img = Image.open(tmp_path)
            text = pytesseract.image_to_string(img, lang='rus+eng')

        doc.recognized_text = text.strip()
        doc.save(update_fields=['recognized_text'])

        return JsonResponse({'status': 'success', 'text': text.strip()})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)

# ============================================================
#  СКАЧАТЬ В ВОРД (WORD)
# ============================================================

@login_required
def download_word(request, doc_id):
    doc = get_object_or_404(Document, id=doc_id)
    
    if not doc.recognized_text:
        return HttpResponse("Нет распознанного текста", status=400)
    
    # Создаем Word документ
    word_doc = DocxDocument()
    word_doc.add_heading(f'Распознанный текст: {doc.file.name}', 0)
    
    # Добавляем текст (разбивая на абзацы)
    for line in doc.recognized_text.split('\n'):
        if line.strip():
            word_doc.add_paragraph(line)
    
    # Сохраняем в буфер
    from io import BytesIO
    buffer = BytesIO()
    word_doc.save(buffer)
    buffer.seek(0)
    
    # Отправляем файл
    response = HttpResponse(
        buffer.read(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )
    response['Content-Disposition'] = f'attachment; filename="recognized_{doc.id}.docx"'
    return response

# ============================================================
#  СООБЩЕНИЕ В СДЕЛКУ
# ============================================================

@login_required
def unassigned_messages(request):
    quick_filter = normalize_quick_filter(request.GET.get('filter'))
    # Получаем все входящие сообщения, которые не привязаны к сделке
    unassigned_incoming = Message.objects.filter(
        deal__isnull=True, direction='in', is_rejected=False
    )
    counts = message_counts()
    new_ids = list(unassigned_incoming.filter(is_read=False).values_list('id', flat=True))

    # Открытие раздела «Неразобранные» отмечает входящие прочитанными
    unassigned_incoming.filter(is_read=False).update(is_read=True)

    messages_list = unassigned_incoming.annotate(
        has_reply=Exists(reply_exists_subquery())
    ).select_related('channel', 'contact', 'company').order_by('-created_at')
    if quick_filter == 'new':
        messages_list = messages_list.filter(id__in=new_ids)
    elif quick_filter == 'unanswered':
        messages_list = messages_list.filter(has_reply=False, no_reply_needed=False)
    messages_list = list(messages_list)
    for msg in messages_list:
        msg.has_attachments = bool(_normalize_attachments(msg.attachments))
    
    # Получаем все активные сделки для выпадающего списка
    deals = Deal.objects.exclude(closing_status__in=['won', 'lost']).order_by('-created_at')
    
    return render(request, 'crm/unassigned_messages.html', {
        'messages': messages_list,
        'deals': deals,
        'quick_filter': quick_filter,
        'filter_counts': counts,
        'filter_urls': quick_filter_urls(request),
    })

@login_required
@require_POST
def assign_message_to_deal(request, message_id):
    # Поддержка JSON (drag-and-drop) и обычного POST (форма)
    if request.content_type == 'application/json':
        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({'status': 'error', 'message': 'Некорректный JSON'}, status=400)
        deal_id = data.get('deal_id')
        is_json = True
    else:
        deal_id = request.POST.get('deal_id')
        is_json = False

    if not deal_id:
        if is_json:
            return JsonResponse({'status': 'error', 'message': 'Выберите сделку'}, status=400)
        flash_messages.error(request, 'Выберите сделку.')
        return redirect('unassigned_messages')

    try:
        message = get_object_or_404(Message, id=message_id)
        deal = get_object_or_404(Deal, id=deal_id)
        message.deal = deal
        message.save(update_fields=['deal'])
        
        if message.external_chat_id:
            Message.objects.filter(
                channel=message.channel,
                external_chat_id=message.external_chat_id,
                deal__isnull=True,
            ).update(deal=deal)

        DealHistory.objects.create(
            deal=deal, user=request.user,
            field_name="Сообщение", old_value="—",
            new_value=f"Привязано сообщение от {message.sender}",
        )

        if is_json:
            return JsonResponse({'status': 'success'})
        flash_messages.success(request, f'Сообщение привязано к сделке {deal.index}.')
        return redirect('unassigned_messages')

    except Exception as e:
        if is_json:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=500)
        flash_messages.error(request, f'Ошибка: {e}')
        return redirect('unassigned_messages')


@login_required
def create_deal_from_message(request, message_id):
    message = get_object_or_404(Message, id=message_id)
    
    if request.method == 'POST':
        # Получаем данные из формы
        title = request.POST.get('title', f'Сделка по сообщению от {message.sender}')
        work_type = request.POST.get('work_type', 'DT')
        amount = request.POST.get('amount', 0)
        company_id = request.POST.get('company')
        
        # Проверяем, что компания выбрана
        if not company_id:
            flash_messages.error(request, 'Выберите компанию для создания сделки.')
            return redirect('create_deal_from_message', message_id=message.id)
            
        company = get_object_or_404(Company, id=company_id)
        
        # Ищем этап "Новый заказ". Если его нет — берём первый, исключая "Неразобранное"
        new_order_stage = PipelineStage.objects.filter(
            is_active=True, 
            name__icontains="Новый"
        ).order_by('order').first()

        if not new_order_stage:
            # Ищем первый активный этап, исключая "Неразобранное" и "Закрыт"
            new_order_stage = PipelineStage.objects.filter(
                is_active=True
            ).exclude(
                name__icontains="Неразобран"
            ).exclude(
                name__icontains="Закрыт"
            ).order_by('order').first()

        deal = Deal.objects.create(
            title=title,
            work_type=work_type,
            amount=amount,
            responsible=request.user,
            stage_ref=new_order_stage,
            company=company,
        )
        
        # Привязываем сообщение к сделке
        message.deal = deal
        message.save(update_fields=['deal'])
        
        # Запись в историю
        DealHistory.objects.create(
            deal=deal, user=request.user,
            field_name="Создание", old_value="—", new_value=f"Сделка создана из сообщения от {message.sender}",
        )
        
        flash_messages.success(request, f'Сделка {deal.index} создана и сообщение привязано к ней.')
        return redirect('deal_detail', deal_id=deal.id)
    
    # --- ЭТОТ БЛОК ВЫПОЛНЯЕТСЯ ДЛЯ GET-ЗАПРОСА (ОТКРЫТИЕ ФОРМЫ) ---
    companies = Company.objects.all().order_by('name')
    preselected_company_id = request.GET.get('company')
    
    return render(request, 'crm/create_deal_from_message.html', {
        'message': message,
        'companies': companies,
        'preselected_company_id': preselected_company_id,
    })

@login_required
def delete_message(request, message_id):
    if request.method == 'POST':
        message = get_object_or_404(Message, id=message_id)
        message.delete()
        flash_messages.success(request, 'Сообщение удалено.')
    return redirect('deals') # Или на 'unassigned_messages'

@login_required
@require_POST
def send_message_from_deal(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    text = (request.POST.get('text') or '').strip()
    files = request.FILES.getlist('attachments')
    channel_id = request.POST.get('channel_id')
    recipient = (request.POST.get('recipient') or '').strip()

    if not text and not files:
        flash_messages.error(request, 'Введите текст или прикрепите файл.')
        return redirect('deal_detail', deal_id=deal.id)

    # --- last_in (один раз) ---
    last_in = deal.messages.filter(direction='in').order_by('-created_at').first()

    # --- Канал ---
    if channel_id:
        channel = Channel.objects.filter(id=channel_id, is_active=True).first()
    elif recipient:
        match_in = deal.messages.filter(
            direction='in', external_chat_id=recipient
        ).select_related('channel').order_by('-id').first()
        if match_in and match_in.channel:
            channel = match_in.channel
        elif last_in and last_in.channel:
            channel = last_in.channel
        else:
            channel = Channel.objects.filter(channel_type='email', is_active=True).first()
    elif last_in and last_in.channel:
        channel = last_in.channel
    else:
        channel = Channel.objects.filter(channel_type='email', is_active=True).first()

    if not channel:
        flash_messages.error(request, 'Не найден канал для отправки.')
        return redirect('deal_detail', deal_id=deal.id)

    # --- Получатель ---
    if not recipient:
        if last_in:
            recipient = last_in.external_chat_id or last_in.sender
        elif deal.company and deal.company.email:
            recipient = deal.company.email

    if not recipient:
        flash_messages.error(request, 'Не указан получатель (chatId / телефон / email).')
        return redirect('deal_detail', deal_id=deal.id)

    author_name = request.user.get_full_name() or request.user.username

    # --- Вложения (сохраняем в MEDIA с уникальными именами) ---
    saved_files = _save_uploaded_message_files(files)
    attach_list = [{'name': item['name'], 'url': item['url']} for item in saved_files]

    # --- Отправка ---
    result = None
    reply_chat_type = None

    # EMAIL
    if channel.channel_type == 'email':
        _, to_email = parseaddr(recipient)
        if not to_email:
            to_email = recipient
        subject = f"Re: {deal.title}"
        signature = f"\n\n--\nС уважением,\n{author_name}\nОтвет сформирован в сервисе Таможенная CRM"
        result = send_email_message(
            channel, to_email, subject, text + signature,
            attachments=files,
        )

    # Telegram напрямую (без Wazzup)
    elif channel.channel_type == 'telegram' and not channel.wazzup_api_key:
        result = send_telegram_message(channel, recipient, text, attachments=files)

    # Wazzup (Telegram / WhatsApp / Avito / Max)
    elif channel.channel_type in ('telegram', 'whatsapp', 'avito', 'max'):
        content_uris = [item['content_uri'] for item in saved_files]

        text_with_signature = f"{author_name}:\n{text}\n---\nТаможенная CRM" if text else ''

        # Повторяем точный chatType входящего сообщения (в т.ч. для Telegram-групп)
        last_in_chat = Message.objects.filter(
            channel=channel, external_chat_id=recipient, direction='in',
        ).exclude(chat_type__isnull=True).exclude(chat_type='').order_by('-id').first()
        if not last_in_chat:
            last_in_chat = deal.messages.filter(
                channel=channel, direction='in', external_chat_id=recipient,
            ).exclude(chat_type__isnull=True).exclude(chat_type='').order_by('-id').first()
        reply_chat_type = last_in_chat.chat_type if last_in_chat else None
        # Safety net for TG groups
        if channel.channel_type == 'telegram' and str(recipient).strip().startswith('-') and not reply_chat_type:
            reply_chat_type = 'telegroup'

        errors = []
        message_id = None
        if text_with_signature:
            r = send_wazzup_message(channel, recipient, text_with_signature, chat_type=reply_chat_type)
            if not r.get('success'):
                errors.append(f"Текст: {r.get('error')}")
            else:
                message_id = r.get('message_id')
                reply_chat_type = r.get('chatType') or reply_chat_type
        for uri in content_uris:
            r = send_wazzup_message(channel, recipient, '', content_uri=uri, chat_type=reply_chat_type)
            if not r.get('success'):
                errors.append(f"Файл: {r.get('error')}")
            else:
                message_id = r.get('message_id') or message_id
                reply_chat_type = r.get('chatType') or reply_chat_type
        if not text_with_signature and not content_uris:
            errors.append('Пустое сообщение')
        result = {'success': not errors, 'error': '; '.join(errors), 'message_id': message_id}

    else:
        flash_messages.error(request, f'Канал {channel.channel_type} не поддерживается.')
        return redirect('deal_detail', deal_id=deal.id)

    if not result or not result.get('success'):
        err = result.get('error', 'Ошибка отправки') if result else 'Нет ответа'
        # перевод кода Wazzup в понятный текст (если функция есть)
        try:
            err = wazzup_error_message(err)
        except NameError:
            pass
        flash_messages.error(request, f"Ошибка отправки: {err}")
        return redirect('deal_detail', deal_id=deal.id)

    # --- Сохраняем исходящее сообщение ---
    external_chat_id = None
    if channel.channel_type == 'email':
        _, external_chat_id = parseaddr(recipient)
    else:
        external_chat_id = recipient

    Message.objects.create(
        deal=deal,
        direction='out',
        text=text,
        author=request.user,
        contact=last_in.contact if last_in else None,
        channel=channel,
        sender=author_name,
        recipient=recipient or '—',
        external_chat_id=external_chat_id,
        chat_type=reply_chat_type if channel.channel_type not in ('email',) else None,
        external_id=result.get('message_id'),
        attachments=json.dumps(attach_list, ensure_ascii=False) if attach_list else None,
    )

    flash_messages.success(request, 'Сообщение отправлено.')
    return redirect('deal_detail', deal_id=deal.id)

# ============================================================
#  ВМЕСТО УДАЛЕНИЯ НЕРАЗОБРАННЫХ СООБЩЕНИЙ МЫ ИХ БУДЕМ ОТКЛЮНЯТЬ
# ============================================================

@login_required
def reject_message(request, message_id):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Только POST'}, status=405)
    message = get_object_or_404(Message, id=message_id)
    message.is_rejected = True
    message.save(update_fields=['is_rejected'])
    return JsonResponse({'status': 'success'})

@login_required
def api_deals_search(request):
    q = (request.GET.get('q') or '').strip()
    qs = Deal.objects.select_related('company').all()
    if q:
        qs = qs.filter(
            Q(index__icontains=q) | Q(title__icontains=q) | Q(company__name__icontains=q)
        )
    qs = qs.order_by('-created_at')[:10]
    return JsonResponse({'results': [
        {'id': d.id, 'index': d.index, 'title': d.title, 'company': d.company.name if d.company else ''}
        for d in qs
    ]})

# ============================================================
#  ЗАКУПКИ ПО СДЕЛКАМ
# ============================================================

def purchase_add(request, deal_id):
    """Добавить закупку к сделке."""
    deal = get_object_or_404(Deal, id=deal_id)
    if request.method == 'POST':
        # supplier может прийти как ID (число) или как название (строка)
        supplier_raw = request.POST.get('supplier', '').strip()
        supplier = None
        if supplier_raw:
            if supplier_raw.isdigit():
                supplier = Supplier.objects.filter(id=int(supplier_raw)).first()
            else:
                # Создаём нового поставщика, если не найден
                supplier, _ = Supplier.objects.get_or_create(
                    name=supplier_raw,
                    defaults={'supplier_type': 'cert_body'}
                )

        purchase = DealPurchase.objects.create(
            deal=deal,
            supplier=supplier,
            purchase_type=request.POST.get('purchase_type', 'certification'),
            description=request.POST.get('description', ''),
            amount=request.POST.get('amount') or 0,
            invoice_number=request.POST.get('invoice_number') or None,
            invoice_date=request.POST.get('invoice_date') or None,
            paid=bool(request.POST.get('paid')),
            created_by=request.user,
        )

        # Загрузка файлов
        for f in request.FILES.getlist('documents'):
            PurchaseDocument.objects.create(
                purchase=purchase,
                doc_type=request.POST.get('doc_type', 'invoice'),
                file=f,
                uploaded_by=request.user,
            )

        messages.success(request, f'Закупка на {purchase.amount} ₽ добавлена. Маржа пересчитана.')
    return redirect('deal_detail', deal_id=deal.id)


def purchase_delete(request, purchase_id):
    """Удалить закупку."""
    purchase = get_object_or_404(DealPurchase, id=purchase_id)
    deal_id = purchase.deal.id
    if request.method == 'POST':
        purchase.delete()
        messages.success(request, 'Закупка удалена.')
    return redirect('deal_detail', deal_id=deal_id)


def purchase_upload_doc(request, purchase_id):
    """Загрузить документ к закупке."""
    purchase = get_object_or_404(DealPurchase, id=purchase_id)
    if request.method == 'POST' and request.FILES.get('file'):
        PurchaseDocument.objects.create(
            purchase=purchase,
            doc_type=request.POST.get('doc_type', 'invoice'),
            file=request.FILES['file'],
            comment=request.POST.get('comment', ''),
            uploaded_by=request.user,
        )
        messages.success(request, 'Документ загружен.')
    return redirect('deal_detail', deal_id=purchase.deal.id)


def purchase_doc_delete(request, doc_id):
    """Удалить документ закупки."""
    doc = get_object_or_404(PurchaseDocument, id=doc_id)
    deal_id = doc.purchase.deal.id
    if request.method == 'POST':
        doc.file.delete(save=False)
        doc.delete()
        messages.success(request, 'Документ удалён.')
    return redirect('deal_detail', deal_id=deal_id)


def supplier_list(request):
    """Список поставщиков + AJAX autocomplete."""
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        q = request.GET.get('q', '')
        suppliers = Supplier.objects.filter(is_active=True, name__icontains=q)[:20]
        data = [{
            'id': s.id,
            'name': s.name,
            'inn': s.inn or '',
            'type': s.get_supplier_type_display(),
        } for s in suppliers]
        return JsonResponse({'results': data})
    suppliers = Supplier.objects.filter(is_active=True).order_by('name')
    return render(request, 'crm/supplier_list.html', {'suppliers': suppliers})


def supplier_create(request):
    """Быстрое создание поставщика (AJAX)."""
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON'}, status=400)
        if not data.get('name'):
            return JsonResponse({'error': 'Название обязательно'}, status=400)
        supplier = Supplier.objects.create(
            name=data['name'].strip(),
            supplier_type=data.get('supplier_type', 'cert_body'),
            inn=data.get('inn') or None,
            phone=data.get('phone') or None,
            email=data.get('email') or None,
        )
        return JsonResponse({
            'id': supplier.id,
            'name': supplier.name,
        })
    return JsonResponse({'error': 'Invalid request'}, status=400)

# ============================================================
#  ОПЦИЯ ЧТОБЫ В СДЕЛКЕ НАЖИМАЯ НА СУММУ МОЖНО БЫЛО БЫ МЕНЯТЬ ЦЕНУ
# ============================================================

@login_required
@require_POST
def update_deal_amount(request, deal_id):
    try:
        data = json.loads(request.body)
        raw_amount = data.get('amount')
        
        if raw_amount is None:
            return JsonResponse({'status': 'error', 'message': 'Сумма не передана'}, status=400)
            
        # 1. Очищаем строку от возможных пробелов и заменяем запятую на точку
        clean_amount = str(raw_amount).replace(',', '.').strip()
        
        try:
            # 2. Преобразуем в Decimal
            new_amount = Decimal(clean_amount)
        except (InvalidOperation, ValueError):
            return JsonResponse({'status': 'error', 'message': 'Некорректный формат суммы'}, status=400)
            
        deal = Deal.objects.get(id=deal_id)
        
        # 3. Сохраняем
        deal.amount = new_amount
        deal.save()
        
        # 4. Возвращаем результат, явно приводя Decimal к float/str для JSON
        return JsonResponse({
            'status': 'success', 
            'amount': float(deal.amount),
            'margin': float(deal.margin),  # Убедитесь, что это свойство есть в модели
            'margin_percent': float(deal.margin_percent) # И это тоже
        })
        
    except Deal.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Сделка не найдена'}, status=404)
    except Exception as e:
        # Если произошла другая ошибка, выведем её в консоль для отладки
        import traceback
        traceback.print_exc() 
        return JsonResponse({'status': 'error', 'message': f'Ошибка сервера: {str(e)}'}, status=500)


# ============================================================
#  Калькулятор таможенных платежей (новый, popup)
# ============================================================

@login_required
def deal_payment_calculator(request, deal_id):
    deal = get_object_or_404(Deal.objects.select_related('company'), id=deal_id)
    direction = request.GET.get('direction') or deal.checklist_type or 'import'
    if direction not in ('import', 'export'):
        direction = 'import'
    from .models import DealPaymentCalculation
    obj = DealPaymentCalculation.objects.filter(deal=deal, direction=direction).first()
    payload = obj.payload if obj and isinstance(obj.payload, dict) else {}
    payload.setdefault('direction', direction)
    payload.setdefault('currency', 'USD')
    payload.setdefault('currency_rate', '')
    payload.setdefault('calc_date', timezone.localdate().isoformat())
    payload.setdefault('incoterms', 'FCA')
    payload.setdefault('delivery_total', '')
    payload.setdefault('delivery_to_border', '')
    payload.setdefault('delivery_after_border', '')
    payload.setdefault('delivery_currency', payload.get('currency', 'USD'))
    payload.setdefault('is_paid', False)
    payload.setdefault('paid_currency', 'RUB')
    payload.setdefault('insurance_paid', False)
    payload.setdefault('insurance_amount', '')
    payload.setdefault('insurance_currency', payload.get('currency', 'USD'))
    payload.setdefault('items', [])
    if not payload['items']:
        payload['items'] = [{
            'product': '', 'qty': '', 'unit': 'шт', 'price': '', 'value': '',
            'origin_country': '', 'brand': '', 'net_weight': '', 'gross_weight': '',
            'tnved_code': '', 'tnved_description': '', 'duty_rate': '', 'vat_rate': '',
            'permit_doc': '', 'permit_note': '', 'extra_unit': ''
        }]
    result = obj.result if obj and isinstance(obj.result, dict) else {}
    from .services_customs_calculator import INCOTERMS, CURRENCIES
    return render(request, 'crm/deal_payment_calculator.html', {
        'deal': deal,
        'direction': direction,
        'calc_payload_json': json.dumps(payload, ensure_ascii=False),
        'calc_result_json': json.dumps(result, ensure_ascii=False),
        'incoterms_choices': INCOTERMS,
        'currency_choices': CURRENCIES,
        'back_url': reverse('deal_detail', args=[deal.id]),
    })


@login_required
@require_POST
def deal_payment_calculator_save(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        return JsonResponse({'success': False, 'error': 'Некорректный JSON'}, status=400)
    direction = (payload.get('direction') or request.GET.get('direction') or deal.checklist_type or 'import').strip().lower()
    if direction not in ('import', 'export'):
        direction = 'import'
    payload['direction'] = direction
    from .services_customs_calculator import compute as compute_payment_calc
    result = compute_payment_calc(payload)
    from .models import DealPaymentCalculation
    obj, _ = DealPaymentCalculation.objects.update_or_create(
        deal=deal, direction=direction,
        defaults={'payload': payload, 'result': result, 'updated_by': request.user, **({'created_by': request.user} if not DealPaymentCalculation.objects.filter(deal=deal, direction=direction).exists() else {})}
    )
    if not obj.created_by_id:
        obj.created_by = request.user
        obj.save(update_fields=['created_by'])
    return JsonResponse({'success': True, 'result': result, 'saved_at': timezone.localtime(obj.updated_at).strftime('%d.%m.%Y %H:%M')})


@login_required
def deal_payment_calculator_data(request, deal_id):
    deal = get_object_or_404(Deal, id=deal_id)
    direction = (request.GET.get('direction') or deal.checklist_type or 'import').strip().lower()
    if direction not in ('import', 'export'):
        direction = 'import'
    from .models import DealPaymentCalculation
    obj = DealPaymentCalculation.objects.filter(deal=deal, direction=direction).first()
    return JsonResponse({
        'success': True,
        'direction': direction,
        'payload': obj.payload if obj else {'direction': direction, 'items': []},
        'result': obj.result if obj else {},
    })


@login_required
def api_calc_tnved_suggest(request):
    from .services_customs_calculator import suggest_tnved
    q = (request.GET.get('q') or request.GET.get('code') or '').strip()
    return JsonResponse({'success': True, 'results': suggest_tnved(q, limit=10)})


@login_required
def api_calc_currency_rate(request):
    from .services_customs_calculator import get_currency_rate as get_calc_currency_rate
    code = (request.GET.get('code') or '').strip().upper()
    on_date = (request.GET.get('date') or '').strip() or None
    if not code:
        return JsonResponse({'success': False, 'error': 'Не указан код валюты'}, status=400)
    if code == 'RUB':
        return JsonResponse({'success': True, 'code': 'RUB', 'rate': '1', 'date': on_date or timezone.localdate().isoformat(), 'source': 'local'})
    try:
        if on_date:
            from datetime import date as _date
            day = _date.fromisoformat(on_date)
        else:
            day = timezone.localdate()
    except Exception:
        day = timezone.localdate()
    rate = get_calc_currency_rate(code, day)
    if rate is None:
        # fallback to declarations API logic via CBR fetch already in declarations; keep simple
        try:
            import requests as _requests
            from lxml import etree as _etree
            resp = _requests.get('https://www.cbr.ru/scripts/XML_daily.asp', params={'date_req': day.strftime('%d/%m/%Y')}, timeout=10)
            resp.raise_for_status()
            root = _etree.fromstring(resp.content)
            actual = root.get('Date') or day.strftime('%d.%m.%Y')
            found = None
            for valute in root.findall('Valute'):
                cc = (valute.findtext('CharCode') or '').strip().upper()
                if cc == code:
                    nominal = D_safe(valute.findtext('Nominal') or '1')
                    value = D_safe((valute.findtext('Value') or '0').replace(',', '.'))
                    if nominal > 0:
                        found = value / nominal
                    break
            if found is not None:
                # cache in CurrencyRate
                from declarations.models import CurrencyRate as _CurrencyRate
                _CurrencyRate.objects.update_or_create(code=code, date=day, defaults={'num_code': '', 'nominal': 1, 'rate': found, 'source': 'cbr'})
                return JsonResponse({'success': True, 'code': code, 'rate': str(found), 'date': actual, 'source': 'cbr'})
        except Exception:
            pass
        return JsonResponse({'success': False, 'error': f'Курс {code} не найден'}, status=404)
    return JsonResponse({'success': True, 'code': code, 'rate': str(rate), 'date': str(day), 'source': 'db'})




@login_required
@require_POST
def deal_payment_calculator_import(request, deal_id):
    """Parse uploaded XLSX/CSV and return rows for the calculator grid."""
    deal = get_object_or_404(Deal, id=deal_id)
    f = request.FILES.get('file')
    if not f:
        return JsonResponse({'success': False, 'error': 'Файл не выбран'}, status=400)
    name = (f.name or '').lower()
    rows = []
    try:
        if name.endswith('.csv'):
            import csv, io
            data = f.read()
            try:
                text = data.decode('utf-8-sig')
            except Exception:
                text = data.decode('cp1251', errors='ignore')
            # detect delimiter
            sample = text[:2000]
            delim = '\t' if sample.count('\t') >= max(sample.count(';'), sample.count(',')) else (';' if sample.count(';') > sample.count(',') else ',')
            for row in csv.reader(io.StringIO(text), delimiter=delim):
                rows.append([str(c or '').strip() for c in row])
        elif name.endswith('.xlsx') or name.endswith('.xlsm'):
            from openpyxl import load_workbook
            wb = load_workbook(f, data_only=True)
            ws = wb.active
            for row in ws.iter_rows(values_only=True):
                rows.append(['' if c is None else str(c).strip() for c in row])
        elif name.endswith('.xls'):
            return JsonResponse({'success': False, 'error': 'Формат .xls не поддерживается. Сохраните как .xlsx или .csv.'}, status=400)
        else:
            return JsonResponse({'success': False, 'error': 'Поддерживаются .xlsx и .csv'}, status=400)
    except Exception as e:
        return JsonResponse({'success': False, 'error': f'Ошибка чтения файла: {e}'}, status=400)

    # drop empty rows
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    # skip header
    if rows:
        joined = ' '.join(rows[0]).lower()
        if 'товар' in joined and ('тн' in joined or 'кол' in joined or 'цена' in joined):
            rows = rows[1:]
    mapped = []
    for c in rows:
        c = list(c) + [''] * 20
        mapped.append({
            'product': c[0], 'qty': c[1], 'unit': c[2] or 'шт', 'price': c[3], 'value': c[4],
            'origin_country': c[5], 'brand': c[6], 'net_weight': c[7], 'gross_weight': c[8],
            'tnved_code': c[9], 'duty_rate': c[10], 'vat_rate': c[11], 'permit_doc': c[12],
        })
    return JsonResponse({'success': True, 'items': mapped, 'count': len(mapped)})
def D_safe(v):
    from decimal import Decimal, InvalidOperation
    try:
        return Decimal(str(v).replace(' ', '').replace(',', '.'))
    except Exception:
        return Decimal('0')
