from .models import DocumentChecklistItem
from .models import Task, StageTaskTemplate
from django.utils import timezone
from datetime import timedelta

# Базовые шаблоны чек-листов для разных типов работ
CHECKLIST_TEMPLATES = {
    # --- Декларирование (импорт/экспорт) ---
    'DT': [
        'Контракт (договор) с иностранным поставщиком',
        'Инвойс (счёт-фактура)',
        'Упаковочный лист',
        'Транспортные документы (CMR, ТТН, авианакладная)',
        'Внешнеторговый контракт (спецификация)',
        'Сертификат происхождения (СТ-1 / Form A)',
        'Документы о соответствии (сертификат/декларация)',
        'Платёжные документы',
        'Договор с брокером',
        'Доверенность на декларанта',
    ],
    # --- Сертификация ---
    'SERT': [
        'Заявка на сертификацию',
        'Техническая документация',
        'Протокол испытаний',
        'Сертификат соответствия',
        'Декларация о соответствии',
        'Акт отбора образцов',
        'Договор с органом по сертификации',
        'Счёт на оплату сертификации',
    ],
    # --- Таможенная стоимость ---
    'KTS': [
        'Заявление на корректировку таможенной стоимости',
        'Документы, подтверждающие стоимость сделки',
        'Прайс-лист поставщика',
        'Счёт-проформа / инвойс',
        'Подтверждение транспортных расходов',
        'Экспортная декларация страны происхождения',
        'Бухгалтерская документация',
        'Калькуляция себестоимости',
    ],
    # --- Юридическая работа ---
    'UR': [
        'Договор на оказание юридических услуг',
        'Доверенность',
        'Заявление / претензия',
        'Копии учредительных документов',
        'Судебные документы (если есть)',
        'Документы по сделке (копии)',
    ],
    # --- Расчёт поставки ---
    'RAS': [
        'Техническое задание на расчёт',
        'Коммерческое предложение',
        'Исходные данные для расчёта',
        'Результаты расчёта',
    ],
    # --- Торговля ---
    'TORG': [
        'Договор поставки',
        'Спецификация',
        'Счёт-фактура',
        'Товарная накладная (ТОРГ-12)',
        'Акт приёмки',
        'Документы по оплате',
    ],
}

# Соответствие типа работы → operation_type чек-листа
WORK_TYPE_TO_OP = {
    'DT': 'import',      # по умолчанию для декларирования — импорт
    'SERT': 'certification',
    'KTS': 'customs_value',
    'UR': 'legal',
    'RAS': 'import',     # если нет отдельного — можно добавить 'calculation', но пока import
    'TORG': 'import',    # аналогично
}


def create_default_checklist(deal):
    """Создаёт базовый чек-лист для сделки на основе типа работы."""
    # Определяем operation_type по типу работы
    op = WORK_TYPE_TO_OP.get(deal.work_type, 'import')

    # Если у сделки уже задан checklist_type (например, экспорт) — используем его,
    # но только если это DT (для остальных он не релевантен)
    if deal.work_type == 'DT' and deal.checklist_type in ('import', 'export'):
        op = deal.checklist_type

    # Определяем список шаблонов
    template = CHECKLIST_TEMPLATES.get(deal.work_type, CHECKLIST_TEMPLATES['DT'])

    for idx, doc_name in enumerate(template):
        DocumentChecklistItem.objects.create(
            deal=deal,
            operation_type=op,
            name=doc_name,
            is_required=True,
            order=idx,
        )

    # Обновляем checklist_type у сделки, чтобы он соответствовал operation_type
    if deal.checklist_type != op:
        deal.checklist_type = op
        deal.save(update_fields=['checklist_type'])

def create_tasks_for_stage(deal, stage, user):
    """Создает задачи для сделки на основе шаблонов этапа."""
    if not stage:
        return
    
    templates = StageTaskTemplate.objects.filter(stage=stage)
    
    for template in templates:
        # Вычисляем дедлайн в зависимости от выбранной единицы
        if template.unit == 'days':
            delta = timedelta(days=template.duration)
        elif template.unit == 'hours':
            delta = timedelta(hours=template.duration)
        elif template.unit == 'minutes':
            delta = timedelta(minutes=template.duration)
        else:
            delta = timedelta(days=1) # По умолчанию 1 день
            
        due_date = timezone.now() + delta
        
        Task.objects.create(
            deal=deal,
            description=template.description,
            due_date=due_date,
            assigned_to=user,
            is_completed=False
        )