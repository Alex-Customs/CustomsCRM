from django.db import models
from django.db.models import Q
from django.contrib.auth.models import User
from django.utils import timezone
from django.db.models.signals import post_save
from django.dispatch import receiver
from core.models import UserProfile, WORK_TYPES
from django.db.models import F, UniqueConstraint
from django.db.models.functions import ExtractYear

# ============================================================
#  КАТАЛОГ УСЛУГ
# ============================================================

class Service(models.Model):
    """Справочник услуг компании (каталог)."""
    UNIT_CHOICES = (
        ('шт', 'Штука'),
        ('усл', 'Услуга'),
        ('час', 'Час'),
        ('день', 'День'),
        ('декларация', 'Декларация'),
        ('кг', 'Килограмм'),
        ('м3', 'Кубометр'),
    )
    
    name = models.CharField("Название услуги", max_length=255)
    code = models.CharField("Код (внутренний)", max_length=50, blank=True, null=True)
    description = models.TextField("Описание", blank=True, null=True)
    
    # Привязка к типу работы (если услуга специфична для декларирования, сертификации и т.д.)
    work_type = models.CharField(
        "Тип работы", 
        max_length=10, 
        choices=WORK_TYPES, 
        blank=True, 
        null=True,
        help_text="Если указан — услуга предлагается только для этого типа работ"
    )
    
    default_price = models.DecimalField(
        "Цена по умолчанию (₽)", 
        max_digits=12, 
        decimal_places=2, 
        default=0,
        help_text="Базовая цена. Может быть переопределена в прайсе компании."
    )
    unit = models.CharField(
        "Единица измерения", 
        max_length=20, 
        choices=UNIT_CHOICES, 
        default='усл'
    )
    
    is_active = models.BooleanField("Активна", default=True)
    order = models.PositiveIntegerField("Порядок", default=0)
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)

    class Meta:
        ordering = ['order', 'name']
        verbose_name = "Услуга (каталог)"
        verbose_name_plural = "Каталог услуг"

    def __str__(self):
        return f"{self.name} ({self.default_price} ₽)"


class CompanyService(models.Model):
    """Прайс-лист конкретной компании (переопределяет default_price)."""
    company = models.ForeignKey(
        'Company',   # <-- строка вместо класса
        on_delete=models.CASCADE, 
        related_name='services',
        verbose_name="Компания"
    )
    service = models.ForeignKey(
        'Service',   # <-- строка вместо класса
        on_delete=models.CASCADE, 
        related_name='company_prices',
        verbose_name="Услуга"
    )
    price = models.DecimalField(
        "Цена для этой компании (₽)", 
        max_digits=12, 
        decimal_places=2,
        help_text="Если указана — используется вместо цены из каталога"
    )
    notes = models.CharField("Примечание", max_length=255, blank=True, null=True)

    class Meta:
        unique_together = ('company', 'service')
        verbose_name = "Услуга компании (прайс)"
        verbose_name_plural = "Прайс-листы компаний"

    def __str__(self):
        return f"{self.company.name} — {self.service.name}: {self.price} ₽"


class Company(models.Model):
    """Карточка клиента (компании)"""
    name = models.CharField("Название компании", max_length=255)
    short_name = models.CharField("Сокращенное название", max_length=255, blank=True, null=True)
    
    inn = models.CharField("ИНН", max_length=12, blank=True, null=True)
    kpp = models.CharField("КПП", max_length=9, blank=True, null=True)
    ogrn = models.CharField("ОГРН", max_length=15, blank=True, null=True)
    legal_address = models.TextField("Юридический адрес", blank=True, null=True)
    dadata_status = models.CharField("Статус (DaData)", max_length=50, blank=True, null=True)
    
    email = models.EmailField("Почта", blank=True, null=True)
    phone = models.CharField("Телефон", max_length=20, blank=True, null=True)
    website = models.URLField("Сайт", blank=True, null=True)
    
    edo = models.CharField("ЭДО (Диадок, СБИС и т.д.)", max_length=255, blank=True, null=True)
    authorized_person = models.CharField("Уполномоченное лицо (ФИО полностью)", max_length=255, blank=True, null=True)
    authorized_person_initials = models.CharField("Инициалы и фамилия (И.И. Иванов)", max_length=255, blank=True, null=True)
    authorized_position = models.CharField("Должность уполномоченного лица", max_length=255, blank=True, null=True)

    bank_name = models.CharField("Название банка", max_length=255, blank=True, null=True)
    bank_account = models.CharField("Расчётный счёт", max_length=30, blank=True, null=True)
    bank_corr = models.CharField("Корр. счёт", max_length=30, blank=True, null=True)
    bank_bik = models.CharField("БИК", max_length=15, blank=True, null=True)

    notes_for_declarants = models.TextField("Пояснения для декларантов", blank=True)
    notes_for_management = models.TextField("Пояснения для руководства", blank=True)

    FTS_LOGIN_TYPE_CHOICES = (
        ('snils', 'СНИЛС'),
        ('inn', 'ИНН физлица'),
        ('login', 'Логин'),
    )
    fts_login_type = models.CharField(
        "Тип логина ФТС", 
        max_length=10, 
        choices=FTS_LOGIN_TYPE_CHOICES, 
        default='snils'
    )
    fts_login = models.CharField("Логин для ФТС", max_length=255, blank=True, null=True)
    fts_password = models.CharField("Пароль для ФТС", max_length=255, blank=True, null=True)



    class Meta:
        verbose_name = "Компания"
        verbose_name_plural = "Компании"

    def __str__(self):
        return self.name


class Broker(models.Model):
    """Брокер (Исполнитель по договору)."""
    BROKER_TYPES = (
        ('IP', 'ИП'),
        ('LE', 'Юридическое лицо'),
    )
    broker_type = models.CharField("Тип брокера", max_length=2, choices=BROKER_TYPES, default='IP')
    
    name = models.CharField("Название", max_length=255)
    short_name = models.CharField("Короткое название", max_length=100, blank=True, null=True)
    inn = models.CharField("ИНН", max_length=12, blank=True, null=True)
    kpp = models.CharField("КПП", max_length=9, blank=True, null=True)
    ogrn = models.CharField("ОГРН", max_length=15, blank=True, null=True)
    address = models.TextField("Юридический адрес", blank=True, null=True)
    director = models.CharField("Директор / ИП (ФИО)", max_length=255, blank=True, null=True)
    phone = models.CharField("Телефон", max_length=20, blank=True, null=True)
    email = models.EmailField("Email", blank=True, null=True)
    edo = models.CharField("ЭДО брокера", max_length=255, blank=True, null=True)
    
    bank_name = models.CharField("Банк", max_length=255, blank=True, null=True)
    bank_account = models.CharField("Расчётный счёт", max_length=30, blank=True, null=True)
    bank_corr = models.CharField("Корр. счёт", max_length=30, blank=True, null=True)
    bank_bik = models.CharField("БИК", max_length=15, blank=True, null=True)
    logo = models.ImageField("Логотип (для счетов)", upload_to='branding/logos/', blank=True, null=True)
    signature = models.ImageField("Подпись (для счетов)", upload_to='branding/signatures/', blank=True, null=True)

    class Meta:
        verbose_name = "Брокер"
        verbose_name_plural = "Брокеры"

    def __str__(self):
        return f"{self.name} ({self.get_broker_type_display()})"


class ContactPerson(models.Model):
    company = models.ForeignKey(Company, related_name='contacts', on_delete=models.CASCADE,
                            verbose_name="Компания", null=True, blank=True)
    full_name = models.CharField("ФИО", max_length=255)
    position = models.CharField("Должность", max_length=255, blank=True, null=True)
    phone = models.CharField("Телефон", max_length=20, blank=True, null=True)
    email = models.EmailField("Email", blank=True, null=True)
    notes = models.TextField("Пояснения", blank=True)
    external_chat_id = models.CharField("ID чата (внешний)", max_length=255, blank=True, null=True)
    avatar_url = models.URLField("Аватар (URL)", blank=True, null=True)

    class Meta:
        verbose_name = "Контактное лицо"
        verbose_name_plural = "Контактные лица"

    def __str__(self):
        return self.full_name


class PipelineStage(models.Model):
    name = models.CharField("Название этапа", max_length=100)
    order = models.PositiveIntegerField("Порядковый номер", default=0)
    color = models.CharField("Цвет (HEX)", max_length=7, default="#4CAF50")
    is_active = models.BooleanField("Активен", default=True)
    work_type = models.CharField("Тип работы (если специфично)", max_length=10, choices=WORK_TYPES, blank=True, null=True)
    description = models.TextField("Описание этапа (для справки)", blank=True, null=True)
    image = models.ImageField("Картинка для справки", upload_to='stage_help/', blank=True, null=True)
    
    class Meta:
        ordering = ['work_type', 'order']
        verbose_name = "Этап воронки"
        verbose_name_plural = "Этапы воронки"

    def __str__(self):
        wt = f" ({self.get_work_type_display()})" if self.work_type else ""
        return f"{self.name}{wt}"


class Deal(models.Model):
    company = models.ForeignKey(Company, related_name='deals', on_delete=models.CASCADE, verbose_name="Компания")
    title = models.CharField("Название сделки", max_length=255)
    index = models.CharField("Индекс сделки", max_length=50, unique=True, blank=True)
    work_type = models.CharField("Тип работы", max_length=10, choices=WORK_TYPES)
    responsible = models.ForeignKey(User, verbose_name="Ответственный", on_delete=models.SET_NULL, null=True)
    stage = models.CharField("Этап (старое)", max_length=100, default="Новый лид")
    stage_ref = models.ForeignKey(PipelineStage, verbose_name="Этап воронки", on_delete=models.SET_NULL, null=True, blank=True, related_name='deals')
    amount = models.DecimalField("Сумма", max_digits=12, decimal_places=2, default=0.00)
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)
    dt_number = models.CharField("Номер ДТ", max_length=50, blank=True, null=True)
    start_date = models.DateField("Дата начала работ", null=True, blank=True)
    end_date = models.DateField("Дата завершения", null=True, blank=True)
    salary_accrued = models.BooleanField("Зарплата начислена", default=False)
    notes = models.TextField(
        'Пояснения по сделке',
        blank=True,
        default='',
        help_text='Свободные заметки: что было, вводные, договорённости, история.'
    )

    # --- ПОЛЯ ДЛЯ ЗАКРЫТИЯ, УСПЕШНОГО И НЕУСПЕШНОГО ---
    CLOSING_STATUS_CHOICES = (
        ('open', 'В работе'),
        ('won', 'Успешно реализована'),
        ('lost', 'Провалена'),
    )
    closing_status = models.CharField("Статус закрытия", max_length=10, choices=CLOSING_STATUS_CHOICES, default='open')
    closing_reason = models.TextField("Причина отказа / Комментарий", blank=True, null=True)
    # -------------------------------

    RESULT_CODE_CHOICES = (
        ('10', '10 - Выпуск разрешен'),
        ('12', '12 - Выпуск с обеспечением'),
        ('90', '90 - Отказ в выпуске'),
    )
    result_code = models.CharField(
        "Код завершения", 
        max_length=2, 
        choices=RESULT_CODE_CHOICES, 
        blank=True, 
        null=True
    )
    # Дополнительные поля для кода 12
    security_amount = models.DecimalField(
        "Сумма обеспечения (₽)", 
        max_digits=12, 
        decimal_places=2, 
        null=True, 
        blank=True
    )
    security_deadline = models.DateField(
        "Срок предоставления документов", 
        null=True, 
        blank=True
    )

    CHECKLIST_TYPE_CHOICES = (
        ('import', 'Импорт'),
        ('export', 'Экспорт'),
        ('certification', 'Сертификация'),
        ('customs_value', 'Таможенная стоимость'),
        ('legal', 'Юридическая работа'),
    )
    checklist_type = models.CharField(
        "Тип чек-листа", 
        max_length=20, 
        choices=CHECKLIST_TYPE_CHOICES, 
        default='import'
    )

    is_paid = models.BooleanField("Оплачено", default=False)

    PAYMENT_TYPE_CHOICES = (
        ('cash', 'Наличные'),
        ('bank', 'Безналичный расчёт'),
        ('card', 'Карта'),
    )
    payment_type = models.CharField(
        "Способ оплаты", 
        max_length=10, 
        choices=PAYMENT_TYPE_CHOICES, 
        default='bank',
        blank=True,
        null=True
    )

    invoice_number = models.CharField("Номер счёта", max_length=50, blank=True, null=True)
    payment_date = models.DateField("Дата оплаты", blank=True, null=True)

    broker = models.ForeignKey(Broker, verbose_name="Брокер", on_delete=models.SET_NULL, null=True, blank=True)
    contract_number = models.CharField("Номер договора", max_length=50, blank=True, null=True)
    contract_date = models.DateField("Дата договора", blank=True, null=True)

    @property
    def all_broker_invoices(self):
        """Все счета по сделке: legacy FK + M2M общие счета (без дублей)."""
        seen = set()
        result = []
        for inv in list(self.invoices.all()) + list(self.broker_invoices.all()):
            if inv.id in seen:
                continue
            seen.add(inv.id)
            result.append(inv)
        return result

    @property
    def total_purchases(self):
        """Сумма всех закупок по сделке (себестоимость)."""
        from django.db.models import Sum
        result = self.purchases.aggregate(total=Sum('amount'))['total']
        return result or 0

    @property
    def margin(self):
        """Маржа = сумма сделки - сумма закупок."""
        return (self.amount or 0) - self.total_purchases

    @property
    def margin_percent(self):
        """Маржа в процентах от суммы сделки."""
        if not self.amount or self.amount == 0:
            return 0
        return round(float(self.margin) / float(self.amount) * 100, 1)

    @property
    def is_certification(self):
        """Является ли сделка сертификацией."""
        return self.work_type == 'SERT'

    class Meta:
        verbose_name = "Сделка"
        verbose_name_plural = "Сделки"

    def save(self, *args, **kwargs):
        if not self.index:
            year = timezone.now().strftime('%y')

            deals_this_year = Deal.objects.filter(
                work_type=self.work_type,
                created_at__year=timezone.now().year
            )

            max_num = 0
            for d in deals_this_year:
                parts = d.index.split('-')
                if len(parts) >= 3:
                    try:
                        num = int(parts[-1])
                        if num > max_num:
                            max_num = num
                    except ValueError:
                        pass

            next_num = max_num + 1
            # Проверяем, что индекс свободен (на случай рассинхрона между work_type и index)
            while Deal.objects.filter(index=f"{year}-{self.work_type}-{next_num}").exists():
                next_num += 1

            self.index = f"{year}-{self.work_type}-{next_num}"

        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.index}] {self.title}"


class DealLink(models.Model):
    """Связь между сделками (например, ДТ ↔ ДТС, ДТ ↔ КТС / юридическая работа)."""
    RELATION_TYPE_CHOICES = (
        ('dt_dts', 'ДТ ↔ ДТС'),
        ('dt_kts', 'ДТ ↔ КТС'),
        ('dt_legal', 'ДТ ↔ Юридическая работа'),
        ('primary', 'Основная / дополнительная'),
        ('related', 'Связанная сделка'),
        ('other', 'Другая связь'),
    )

    from_deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name='links_from', verbose_name="Сделка 1")
    to_deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name='links_to', verbose_name="Сделка 2")
    relation_type = models.CharField("Тип связи", max_length=20, choices=RELATION_TYPE_CHOICES, default='related')
    comment = models.TextField("Комментарий", blank=True, null=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Кто связал")
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)

    class Meta:
        verbose_name = "Связь сделок"
        verbose_name_plural = "Связи сделок"
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['from_deal', 'to_deal', 'relation_type'], name='unique_deal_link'),
        ]

    def __str__(self):
        return f"{self.from_deal.index} ↔ {self.to_deal.index} ({self.get_relation_type_display()})"

    def get_other(self, deal):
        """Возвращает вторую сделку связи относительно переданной."""
        if deal and self.from_deal_id == deal.id:
            return self.to_deal
        return self.from_deal


class Task(models.Model):
    TASK_TYPES = (
        ('call', 'Звонок'),
        ('meeting', 'Встреча'),
        ('email', 'Письмо'),
        ('doc', 'Документ'),
        ('other', 'Другое'),
    )

    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name='tasks', null=True, blank=True, verbose_name="Сделка")
    description = models.CharField("Что сделать", max_length=255)
    due_date = models.DateTimeField("Дедлайн")
    is_completed = models.BooleanField("Выполнено", default=False)
    is_personal = models.BooleanField("Личная задача", default=False)
    file = models.FileField("Файл", upload_to='task_files/', blank=True, null=True)
    image = models.ImageField("Картинка", upload_to='task_images/', blank=True, null=True)
    project = models.ForeignKey('Project', on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks', verbose_name="Проект")
    task_type = models.CharField("Тип задачи", max_length=20, choices=TASK_TYPES, default='other')
    result = models.TextField("Результат / Комментарий", blank=True, null=True)
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='subtasks', verbose_name="Родительская задача")
    
    # Кто выполняет и кто поставил (только по одному разу!)
    assigned_to = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tasks_assigned', verbose_name="Исполнитель")
    assigned_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks_created', verbose_name="Постановщик")
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)
    RECURRENCE_CHOICES = [
        ('none', 'Не повторяется'),
        ('daily', 'Ежедневно'),
        ('weekly', 'Еженедельно'),
        ('monthly', 'Ежемесячно'),
    ]
    recurrence = models.CharField("Повторение", max_length=10, choices=RECURRENCE_CHOICES, default='none')


    class Meta:
        verbose_name = "Задача"
        verbose_name_plural = "Задачи"
        ordering = ['-due_date']

    def __str__(self):
        return f"{self.get_task_type_display()}: {self.description[:30]}"


def upload_to(instance, filename):
    return f'deals/{instance.deal.index}/{filename}'

class TaskType(models.Model):
    code = models.CharField("Код", max_length=20, unique=True)
    name = models.CharField("Название", max_length=100)
    icon = models.CharField("Иконка", max_length=10, default='📌')
    color = models.CharField("Цвет", max_length=7, default='#4CAF50')
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

class TaskChecklistItem(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='checklist_items')
    text = models.CharField("Пункт", max_length=255)
    is_done = models.BooleanField("Выполнено", default=False)
    order = models.PositiveIntegerField(default=0)

class Project(models.Model):
    STATUS_CHOICES = [
        ('idea', 'Идея'),
        ('planned', 'Запланирован'),
        ('active', 'В работе'),
        ('paused', 'На паузе'),
        ('done', 'Завершён'),
    ]

    name = models.CharField("Название", max_length=255)
    description = models.TextField("Описание", blank=True, null=True)
    goal = models.TextField("Цель", blank=True, null=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='projects')
    color = models.CharField("Цвет", max_length=7, default='#4CAF50')
    status = models.CharField("Статус", max_length=20, choices=STATUS_CHOICES, default='active')
    start_date = models.DateField("Начало", null=True, blank=True)
    end_date = models.DateField("Завершение", null=True, blank=True)
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField("Дата создания", default=timezone.now)

    class Meta:
        ordering = ['order', 'name']
        verbose_name = "Проект"
        verbose_name_plural = "Проекты"

    def __str__(self):
        return self.name

    @property
    def total_tasks(self):
        return self.tasks.count()

    @property
    def done_tasks(self):
        return self.tasks.filter(is_completed=True).count()

    @property
    def progress(self):
        total = self.total_tasks
        return round((self.done_tasks / total) * 100) if total else 0

class ProjectNote(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='notes')
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    text = models.TextField("Заметка")
    created_at = models.DateTimeField("Дата", auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Заметка проекта"
        verbose_name_plural = "Заметки проектов"

    def __str__(self):
        return f"{self.project.name}: {self.text[:30]}"

class Document(models.Model):
    deal = models.ForeignKey(Deal, related_name='documents', on_delete=models.CASCADE, verbose_name="Сделка")
    file = models.FileField(upload_to=upload_to, verbose_name="Файл")
    doc_type = models.CharField("Тип документа", max_length=100, blank=True, null=True)
    uploaded_at = models.DateTimeField("Дата загрузки", auto_now_add=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Кто загрузил")
    recognized_text = models.TextField("Распознанный текст", blank=True, null=True)
    yandex_path = models.CharField("Путь на Яндекс.Диске", max_length=1024, blank=True, null=True)
    yandex_synced_at = models.DateTimeField("Загружено на Яндекс.Диск", blank=True, null=True)
    yandex_error = models.TextField("Ошибка синхронизации с Яндекс.Диском", blank=True, null=True)
    local_copy_delete_after = models.DateTimeField("Удалить локальную копию после", blank=True, null=True)

    class Meta:
        verbose_name = "Документ"
        verbose_name_plural = "Документы"


class CalculationHistory(models.Model):
    deal = models.ForeignKey(Deal, related_name='calculations', on_delete=models.CASCADE)
    tnved_code = models.CharField("Код ТН ВЭД", max_length=20)
    customs_value = models.FloatField("Таможенная стоимость")
    currency = models.CharField("Валюта", max_length=3, default="RUB")
    duty = models.FloatField("Пошлина", default=0)
    vat = models.FloatField("НДС", default=0)
    total_payments = models.FloatField("Итого платежей", default=0)
    created_at = models.DateTimeField("Дата расчёта", auto_now_add=True)

    class Meta:
        verbose_name = "История расчётов"
        verbose_name_plural = "История расчётов"

    def __str__(self):
        return f"{self.deal_id} {self.tnved_code} {self.total_payments}"


class DealHistory(models.Model):
    deal = models.ForeignKey(Deal, related_name='history', on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    field_name = models.CharField("Поле", max_length=100)
    old_value = models.TextField("Было", blank=True, null=True)
    new_value = models.TextField("Стало", blank=True, null=True)
    changed_at = models.DateTimeField("Дата изменения", auto_now_add=True)

    class Meta:
        ordering = ['-changed_at']
        verbose_name = "История изменений"
        verbose_name_plural = "История изменений"

class DealNote(models.Model):
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name='note_history')
    text = models.TextField('Текст пояснения')
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Пояснение по сделке'
        verbose_name_plural = 'Пояснения по сделкам'


class DocumentChecklistItem(models.Model):
    OPERATION_CHOICES = (
        ('import', 'Импорт'),
        ('export', 'Экспорт'),
    )
    
    deal = models.ForeignKey(Deal, related_name='checklist', on_delete=models.CASCADE)
    # НОВОЕ ПОЛЕ
    operation_type = models.CharField("Тип операции", max_length=20, choices=OPERATION_CHOICES, default='import')
    
    name = models.CharField("Название документа", max_length=255)
    is_required = models.BooleanField("Обязательный", default=True)
    is_received = models.BooleanField("Получен", default=False)
    comment = models.CharField("Комментарий", max_length=255, blank=True, null=True)
    order = models.PositiveIntegerField("Порядок", default=0)
    file = models.ForeignKey('Document', on_delete=models.SET_NULL, null=True, blank=True, related_name='checklist_items')
    doc_number = models.CharField("Номер документа", max_length=100, blank=True, null=True)
    doc_date = models.DateField("Дата документа", blank=True, null=True)
    is_uploaded_to_fts = models.BooleanField("Загружен на ФТС", default=False)
    missing_reason = models.TextField("Причина отсутствия документа", blank=True, null=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = "Пункт чек-листа"
        verbose_name_plural = "Пункты чек-листа"


class StageTaskTemplate(models.Model):
    stage = models.ForeignKey(PipelineStage, on_delete=models.CASCADE, related_name='task_templates')
    description = models.CharField("Что сделать", max_length=255)
    duration = models.PositiveIntegerField("Срок выполнения", default=1)
    unit = models.CharField("Единица измерения", max_length=10, choices=[('days', 'Дней'), ('hours', 'Часов'), ('minutes', 'Минут')], default='days')
    assigned_role = models.CharField("Кому назначить", max_length=50, blank=True, null=True)
    
    class Meta:
            ordering = ['stage__order', 'id']
            verbose_name = "Шаблон задачи"
            verbose_name_plural = "Шаблоны задач по этапам"


def upload_contract_to(instance, filename):
    # Формируем путь: contracts/{broker_name}/{filename}
    broker_name = instance.broker.name.replace(' ', '_') if instance.broker else 'unknown'
    return f'contracts/{broker_name}/{filename}'

class BrokerContract(models.Model):
    broker = models.ForeignKey(Broker, on_delete=models.CASCADE, related_name='contracts', verbose_name="Брокер")
    contract_number = models.CharField("Номер договора", max_length=50)
    contract_date = models.DateField("Дата договора", default=timezone.now)
    
    # ТОЛЬКО ОДНО ПОЛЕ DEAL
    deal = models.ForeignKey(Deal, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Сделка")
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Клиент")
    
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Кто создал")
    created_at = models.DateTimeField("Дата создания записи", auto_now_add=True)
    
    file = models.FileField("Файл договора", upload_to=upload_contract_to, blank=True, null=True)
    comment = models.TextField("Комментарий / Примечание", blank=True, null=True)

    class Meta:
        verbose_name = "Договор с брокером"
        verbose_name_plural = "Реестр договоров (Брокеры)"
        ordering = ['-contract_date', '-id']

    def __str__(self):
        return f"№ {self.contract_number} от {self.contract_date} ({self.broker.name})"


def upload_invoice_to(instance, filename):
    return f'invoices/{instance.broker.name}/{filename}'

class BrokerInvoice(models.Model):
    broker = models.ForeignKey(Broker, on_delete=models.CASCADE, related_name='invoices', verbose_name="Брокер")
    contract = models.ForeignKey(
        BrokerContract, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='invoices', verbose_name="Договор с брокером"
    )
    deal = models.ForeignKey(Deal, on_delete=models.SET_NULL, null=True, blank=True, related_name='invoices', verbose_name="Сделка")
    deals = models.ManyToManyField(
        Deal, blank=True, related_name='broker_invoices',
        verbose_name="Сделки (общий счёт)"
    )
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Клиент (компания)")
    invoice_number = models.CharField("Номер счёта", max_length=50)
    invoice_date = models.DateField("Дата счёта", default=timezone.now)
    amount = models.DecimalField("Сумма", max_digits=12, decimal_places=2, default=0.00)
    file = models.FileField("Файл счёта", upload_to=upload_invoice_to, blank=True, null=True)
    is_paid = models.BooleanField("Оплачен", default=False)
    comment = models.TextField("Комментарий", blank=True, null=True)
    created_at = models.DateTimeField("Дата создания записи", auto_now_add=True)
    services = models.ManyToManyField(
        Service, 
        blank=True, 
        related_name='invoices',
        verbose_name="Услуги в счёте"
    )

    class Meta:
        verbose_name = "Счёт брокера"
        verbose_name_plural = "Счета брокеров"
        ordering = ['-invoice_date', '-id']
        constraints = [
            # Уникальность номера счета для конкретного брокера в рамках одного года
            UniqueConstraint(
                F('broker'),
                F('invoice_number'),
                ExtractYear('invoice_date'),
                name='unique_invoice_number_per_broker_year'
            )
        ]

    def __str__(self):
        return f"Счёт №{self.invoice_number} от {self.broker.name}"

    @property
    def all_deals(self):
        """Все сделки счёта: M2M + legacy FK deal (без дублей)."""
        items = list(self.deals.select_related('company').all())
        if self.deal_id and all(d.id != self.deal_id for d in items):
            if self.deal:
                items.insert(0, self.deal)
        return items

    @property
    def all_deal_ids(self):
        ids = list(self.deals.values_list('id', flat=True))
        if self.deal_id and self.deal_id not in ids:
            ids.insert(0, self.deal_id)
        return ids

    def sync_deals(self):
        """Синхронизирует legacy FK deal <-> M2M deals."""
        if self.deal_id and not self.deals.filter(pk=self.deal_id).exists():
            self.deals.add(self.deal_id)


def upload_closing_doc_to(instance, filename):
    return f'closing_docs/{instance.company.name}/{filename}'

class ClosingDocument(models.Model):
    DOC_TYPES = (
        ('act', 'Акт выполненных работ'),
        ('upd', 'УПД'),
        ('invoice', 'Счёт-фактура'),
        ('other', 'Другое'),
    )
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='closing_docs', verbose_name="Компания")
    deal = models.ForeignKey(Deal, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Сделка")
    doc_type = models.CharField("Тип документа", max_length=20, choices=DOC_TYPES, default='act')
    doc_number = models.CharField("Номер документа", max_length=50)
    doc_date = models.DateField("Дата документа", default=timezone.now)
    amount = models.DecimalField("Сумма", max_digits=12, decimal_places=2, default=0.00)
    file = models.FileField("Файл документа", upload_to=upload_closing_doc_to, blank=True, null=True)
    comment = models.TextField("Комментарий", blank=True, null=True)
    created_at = models.DateTimeField("Дата создания записи", auto_now_add=True)

    class Meta:
        verbose_name = "Закрывающий документ"
        verbose_name_plural = "Закрывающие документы"
        ordering = ['-doc_date', '-id']

    def __str__(self):
        return f"{self.get_doc_type_display()} №{self.doc_number} от {self.company.name}"

class DeclarationCheckReport(models.Model):
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name='check_reports', verbose_name="Сделка")
    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name="Кто проверял")
    created_at = models.DateTimeField("Дата проверки", auto_now_add=True)
    
    # Здесь будем хранить JSON с ответами (вопрос - ответ - статус)
    data = models.JSONField("Результаты проверки", default=dict)
    
    # Итоговый статус: все ли пройдено
    is_success = models.BooleanField("Успешно пройден", default=False)

    class Meta:
        verbose_name = "Отчет самопроверки ДТ"
        verbose_name_plural = "Отчеты самопроверки ДТ"
        ordering = ['-created_at']

    def __str__(self):
        return f"Проверка {self.deal.index} от {self.created_at.strftime('%d.%m.%Y %H:%M')}"


# ============================================================
#  ЗАКУПКИ УСЛУГ ПО СДЕЛКЕ (СЕБЕСТОИМОСТЬ)
# ============================================================

def upload_purchase_doc_to(instance, filename):
    try:
        deal_index = instance.purchase.deal.index
    except Exception:
        deal_index = 'unknown'
    return f'purchases/{deal_index}/{filename}'


class Supplier(models.Model):
    """Поставщик услуг (сертификационный орган, лаборатория, СВХ и т.п.)."""
    # Типы поставщиков
    SUPPLIER_TYPES = (
        ('cert_body', 'Орган по сертификации'),
        ('lab', 'Испытательная лаборатория'),
        ('broker', 'Таможенный брокер'),
        ('svh', 'Склад временного хранения'),
        ('logistic', 'Логистика'),
        ('translator', 'Переводчик / нотариус'),
        ('other', 'Прочее'),
    )
    supplier_type = models.CharField(
        "Тип поставщика",
        max_length=20,
        choices=SUPPLIER_TYPES,
        default='cert_body'
    )
    name = models.CharField("Название", max_length=255)
    inn = models.CharField("ИНН", max_length=12, blank=True, null=True)
    kpp = models.CharField("КПП", max_length=9, blank=True, null=True)
    ogrn = models.CharField("ОГРН", max_length=15, blank=True, null=True)
    address = models.TextField("Адрес", blank=True, null=True)
    phone = models.CharField("Телефон", max_length=30, blank=True, null=True)
    email = models.EmailField("Email", blank=True, null=True)
    contact_person = models.CharField("Контактное лицо", max_length=255, blank=True, null=True)
    notes = models.TextField("Примечания", blank=True, null=True)

    bank_name = models.CharField("Банк", max_length=255, blank=True, null=True)
    bank_account = models.CharField("Расчётный счёт", max_length=30, blank=True, null=True)
    bank_corr = models.CharField("Корр. счёт", max_length=30, blank=True, null=True)
    bank_bik = models.CharField("БИК", max_length=15, blank=True, null=True)

    is_active = models.BooleanField("Активен", default=True)
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)

    class Meta:
        verbose_name = "Поставщик услуг"
        verbose_name_plural = "Поставщики услуг"
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.get_supplier_type_display()})"


class DealPurchase(models.Model):
    """Закупка услуги по сделке (себестоимость).
    
    Для сделки типа «Сертификация» (SERT) — покупка услуги 
    у сертификационного органа.
    Итоговая маржа = Deal.amount - сумма всех DealPurchase.amount.
    """
    PURCHASE_TYPES = (
        ('certification', 'Сертификация'),
        ('laboratory', 'Лабораторные испытания'),
        ('certificate', 'Сертификат / декларация'),
        ('broker', 'Услуги брокера'),
        ('svh', 'Склад временного хранения'),
        ('delivery', 'Доставка / логистика'),
        ('translation', 'Перевод / нотариат'),
        ('other', 'Прочее'),
    )

    deal = models.ForeignKey(
        Deal,
        on_delete=models.CASCADE,
        related_name='purchases',
        verbose_name="Сделка"
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='purchases',
        verbose_name="Поставщик"
    )
    purchase_type = models.CharField(
        "Тип закупки",
        max_length=30,
        choices=PURCHASE_TYPES,
        default='certification'
    )
    description = models.CharField(
        "Описание услуги",
        max_length=500,
        help_text="Например: «Сертификат соответствия ТР ТС 007/2011»"
    )
    amount = models.DecimalField(
        "Сумма закупки (₽)",
        max_digits=12,
        decimal_places=2,
        default=0
    )
    paid = models.BooleanField("Оплачено поставщику", default=False)
    payment_date = models.DateField("Дата оплаты", blank=True, null=True)

    invoice_number = models.CharField("Номер счёта поставщика", max_length=100, blank=True, null=True)
    invoice_date = models.DateField("Дата счёта", blank=True, null=True)

    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_purchases',
        verbose_name="Кто создал"
    )
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлено", auto_now=True)

    class Meta:
        verbose_name = "Закупка по сделке"
        verbose_name_plural = "Закупки по сделкам"
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.get_purchase_type_display()}: {self.description[:50]} — {self.amount} ₽"


class PurchaseDocument(models.Model):
    """Документ закупки (счёт, акт, договор, сертификат от поставщика)."""
    DOC_TYPES = (
        ('invoice', 'Счёт на оплату'),
        ('act', 'Акт выполненных работ'),
        ('contract', 'Договор'),
        ('certificate', 'Сертификат / Декларация'),
        ('payment', 'Платёжное поручение'),
        ('other', 'Прочее'),
    )
    purchase = models.ForeignKey(
        DealPurchase,
        on_delete=models.CASCADE,
        related_name='documents',
        verbose_name="Закупка"
    )
    doc_type = models.CharField("Тип документа", max_length=20, choices=DOC_TYPES, default='invoice')
    file = models.FileField("Файл", upload_to=upload_purchase_doc_to)
    comment = models.CharField("Комментарий", max_length=255, blank=True, null=True)
    uploaded_at = models.DateTimeField("Загружено", auto_now_add=True)
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='uploaded_purchase_docs',
        verbose_name="Кто загрузил"
    )

    class Meta:
        verbose_name = "Документ закупки"
        verbose_name_plural = "Документы закупок"
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.get_doc_type_display()} ({self.purchase})"
class DealPaymentCalculation(models.Model):
    DIRECTION_CHOICES = (
        ('import', 'Импорт'),
        ('export', 'Экспорт'),
    )

    deal = models.ForeignKey(Deal, related_name='payment_calculations', on_delete=models.CASCADE, verbose_name="Сделка")
    direction = models.CharField("Направление", max_length=10, choices=DIRECTION_CHOICES, default='import')
    payload = models.JSONField("Данные калькулятора", default=dict, blank=True)
    result = models.JSONField("Результат расчёта", default=dict, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='payment_calculations_created', verbose_name="Кто создал")
    updated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='payment_calculations_updated', verbose_name="Кто изменил")
    created_at = models.DateTimeField("Создано", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлено", auto_now=True)

    class Meta:
        verbose_name = "Калькулятор платежей по сделке"
        verbose_name_plural = "Калькуляторы платежей по сделкам"
        constraints = [
            models.UniqueConstraint(fields=['deal', 'direction'], name='unique_deal_payment_calc_direction'),
        ]
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.deal_id} {self.direction}"


