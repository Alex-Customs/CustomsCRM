from .models import DocumentChecklistItem
from .models import Task, StageTaskTemplate
from django.utils import timezone
from datetime import timedelta

# Базовые шаблоны чек-листов для разных типов работ
CHECKLIST_TEMPLATES = {
    'DT': [  # Декларирование
        "Контракт (договор) с иностранным поставщиком",
        "Инвойс (счёт-фактура)",
        "Упаковочный лист",
        "Транспортные документы (CMR, ТТН, авианакладная)",
        "Внешнеторговый контракт (спецификация)",
        "Сертификаты / Декларации соответствия (если требуется)",
        "Платёжные документы (подтверждение оплаты)",
    ],
    'SERT': [  # Сертификация
        "Заявка на сертификацию",
        "Технические характеристики товара",
        "Реквизиты компании",
        "Образцы продукции (если нужно)",
        "Копия контракта",
    ],
    'KTS': [  # Таможенная стоимость
        "Контракт",
        "Инвойс",
        "Документы об оплате (свифт)",
        "Транспортные расходы",
        "Бухгалтерские документы по товару",
    ],
    'UR': [  # Юридическая работа
        "Решение о назначении административного наказания (если есть)",
        "Требование таможни",
        "Документы на товар",
    ],
    'RAS': [  # Расчёт поставки
        "Инвойс",
        "Упаковочный лист",
        "Запрос клиента",
    ],
    'TORG': [  # Торговля
        "Счёт на оплату",
        "Договор купли-продажи",
    ]
}

def create_default_checklist(deal):
    """Создает базовый чек-лист для сделки на основе типа работы."""
    template = CHECKLIST_TEMPLATES.get(deal.work_type, [])
    for idx, doc_name in enumerate(template):
        DocumentChecklistItem.objects.create(
            deal=deal,
            name=doc_name,
            is_required=True,
            order=idx,
        )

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