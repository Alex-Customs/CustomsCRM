from django.db import models
from django.db.models import Q
from django.contrib.auth.models import User
from django.utils import timezone
from django.db.models.signals import post_save
from django.dispatch import receiver


WORK_TYPES = (
    ('DT', 'Декларирование'),
    ('SERT', 'Сертификация'),
    ('KTS', 'Таможенная стоимость'),
    ('UR', 'Юридическая работа'),
    ('RAS', 'Расчёт поставки'),
    ('TORG', 'Торговля'),
)


class Company(models.Model):
    """Карточка клиента (компании)"""
    name = models.CharField("Название компании", max_length=255)
    short_name = models.CharField("Сокращенное название", max_length=255, blank=True, null=True)
    
    inn = models.CharField("ИНН", max_length=12, blank=True, null=True)
    kpp = models.CharField("КПП", max_length=9, blank=True, null=True)
    ogrn = models.CharField("ОГРН", max_length=15, blank=True, null=True)
    legal_address = models.TextField("Юридический адрес", blank=True, null=True)
    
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

    class Meta:
        verbose_name = "Брокер"
        verbose_name_plural = "Брокеры"

    def __str__(self):
        return f"{self.name} ({self.get_broker_type_display()})"


class ContactPerson(models.Model):
    company = models.ForeignKey(Company, related_name='contacts', on_delete=models.CASCADE, verbose_name="Компания")
    full_name = models.CharField("ФИО", max_length=255)
    position = models.CharField("Должность", max_length=255, blank=True, null=True)
    phone = models.CharField("Телефон", max_length=20, blank=True, null=True)
    email = models.EmailField("Email", blank=True, null=True)
    notes = models.TextField("Пояснения", blank=True)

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

    is_paid = models.BooleanField("Оплачено", default=False)
    invoice_number = models.CharField("Номер счёта", max_length=50, blank=True, null=True)
    payment_date = models.DateField("Дата оплаты", blank=True, null=True)

    broker = models.ForeignKey(Broker, verbose_name="Брокер", on_delete=models.SET_NULL, null=True, blank=True)
    contract_number = models.CharField("Номер договора", max_length=50, blank=True, null=True)
    contract_date = models.DateField("Дата договора", blank=True, null=True)

    class Meta:
        verbose_name = "Сделка"
        verbose_name_plural = "Сделки"

    def save(self, *args, **kwargs):
        if not self.index:
            year = timezone.now().strftime('%y')
            count = Deal.objects.filter(work_type=self.work_type, created_at__year=timezone.now().year).count() + 1
            self.index = f"{year}-{self.work_type}-{count}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.index}] {self.title}"


class Task(models.Model):
    deal = models.ForeignKey(Deal, related_name='tasks', on_delete=models.CASCADE, verbose_name="Сделка")
    description = models.CharField("Что сделать", max_length=255)
    due_date = models.DateTimeField("Дедлайн")
    is_completed = models.BooleanField("Выполнено", default=False)
    assigned_to = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name="Исполнитель")

    class Meta:
        verbose_name = "Задача"
        verbose_name_plural = "Задачи"


def upload_to(instance, filename):
    return f'deals/{instance.deal.index}/{filename}'

class Document(models.Model):
    deal = models.ForeignKey(Deal, related_name='documents', on_delete=models.CASCADE, verbose_name="Сделка")
    file = models.FileField(upload_to=upload_to, verbose_name="Файл")
    doc_type = models.CharField("Тип документа", max_length=100, blank=True, null=True)
    uploaded_at = models.DateTimeField("Дата загрузки", auto_now_add=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Кто загрузил")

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


class Channel(models.Model):
    CHANNEL_TYPES = (
        ('telegram', 'Telegram'), ('whatsapp', 'WhatsApp'), ('email', 'Email'),
        ('avito', 'Avito'), ('max', 'Макс'), ('phone', 'Телефон'),
    )
    name = models.CharField("Название", max_length=100)
    channel_type = models.CharField("Тип канала", max_length=20, choices=CHANNEL_TYPES)
    is_active = models.BooleanField("Активен", default=True)
    bot_token = models.CharField("Токен бота", max_length=255, blank=True, null=True)
    imap_server = models.CharField("IMAP сервер", max_length=255, blank=True, null=True)
    imap_port = models.IntegerField("IMAP порт", default=993, blank=True, null=True)
    smtp_server = models.CharField("SMTP сервер", max_length=255, blank=True, null=True)
    smtp_port = models.IntegerField("SMTP порт", default=587, blank=True, null=True)
    email_login = models.CharField("Email логин", max_length=255, blank=True, null=True)
    email_password = models.CharField("Email пароль", max_length=255, blank=True, null=True)
    wazzup_api_key = models.CharField("Ключ API Wazzup", max_length=255, blank=True, null=True)
    wazzup_channel_id = models.CharField("ID канала в Wazzup", max_length=100, blank=True, null=True)

    class Meta:
        verbose_name = "Канал связи"
        verbose_name_plural = "Каналы связи"


class Message(models.Model):
    company = models.ForeignKey(Company, related_name='messages', on_delete=models.CASCADE, null=True, blank=True)
    contact = models.ForeignKey(ContactPerson, related_name='messages', on_delete=models.SET_NULL, null=True, blank=True)
    deal = models.ForeignKey(Deal, related_name='messages', on_delete=models.SET_NULL, null=True, blank=True)
    channel = models.ForeignKey(Channel, related_name='messages', on_delete=models.CASCADE)
    direction = models.CharField("Направление", max_length=10, choices=[('in', 'Входящее'), ('out', 'Исходящее')], default='in')
    external_id = models.CharField("ID во внешней системе", max_length=255, blank=True, null=True)
    external_chat_id = models.CharField("ID чата во внешней системе", max_length=255, blank=True, null=True, db_index=True)
    sender = models.CharField("Отправитель", max_length=255, blank=True, null=True)
    recipient = models.CharField("Получатель", max_length=255, blank=True, null=True)
    text = models.TextField("Текст")
    attachment = models.FileField("Вложение", upload_to='messages/', blank=True, null=True)
    created_at = models.DateTimeField("Дата", auto_now_add=True)
    is_read = models.BooleanField("Прочитано", default=False)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Сообщение"
        verbose_name_plural = "Сообщения"


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    avatar = models.ImageField("Аватар", upload_to='avatars/', blank=True, null=True)
    phone = models.CharField("Телефон", max_length=20, blank=True, null=True)
    
    birth_date = models.DateField("Дата рождения", blank=True, null=True)
    education_institution = models.CharField("Институт / Университет", max_length=255, blank=True, null=True)
    education_faculty = models.CharField("Факультет / Специальность", max_length=255, blank=True, null=True)
    education_year = models.PositiveIntegerField("Год окончания", blank=True, null=True)
    personnel_number = models.CharField("Табельный номер", max_length=50, blank=True, null=True)
    hire_date = models.DateField("Дата приема на работу", blank=True, null=True)

    THEME_CHOICES = (('dark', 'Тёмная'), ('light', 'Светлая'), ('santorini', 'Санторини'), ('bukhara', 'Бухара'), ('spring', 'Весенняя'), ('dubai', 'Дубаи'))
    theme = models.CharField("Тема", max_length=20, choices=THEME_CHOICES, default='dark')
    accent_color = models.CharField("Цвет акцента", max_length=7, default='#4CAF50')
    bg_image = models.ImageField("Фоновый рисунок", upload_to='backgrounds/', blank=True, null=True)
    bg_opacity = models.FloatField("Прозрачность фона", default=0.2)

    # --- ДЕКОР САЙДБАРА ---
    sidebar_deco_image = models.ImageField(
        "Декор сайдбара (картинка-паттерн)",
        upload_to='sidebar_decor/',
        blank=True, null=True,
        help_text="Загрузите PNG с прозрачностью. Узор будет повторяться по сайдбару."
    )
    sidebar_deco_size = models.PositiveIntegerField(
        "Размер узора (px)", default=200,
        help_text="Чем больше — тем крупнее узор и реже повторяется."
    )
    sidebar_deco_opacity = models.FloatField(
        "Прозрачность декора", default=0.15,
        help_text="0 — невидимо, 1 — полностью видно. Рекомендуется 0.1–0.25."
    )

    DECLARATION_LAYOUT_CHOICES = (
        ('ved', 'ВЭД-декларант (окна)'),
        ('alta', 'Альта-ГТД (список)'),
        ('custom', 'Пользовательская'),
    )
    declaration_layout_preset = models.CharField(
        "Раскладка ДТ", 
        max_length=20, 
        choices=DECLARATION_LAYOUT_CHOICES, 
        default='ved'
    )

    class Meta:
        verbose_name = "Профиль пользователя"
        verbose_name_plural = "Профили пользователей"

    def __str__(self):
        return f"Профиль {self.user.username}"


class Child(models.Model):
    employee = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='children', verbose_name="Сотрудник")
    name = models.CharField("Имя ребенка", max_length=255)
    birth_date = models.DateField("Дата рождения")

    class Meta:
        verbose_name = "Ребенок"
        verbose_name_plural = "Дети"

    def __str__(self):
        return f"{self.name} ({self.employee.user.username})"


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created: UserProfile.objects.create(user=instance)

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    if hasattr(instance, 'profile'): instance.profile.save()


class Salary(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='salaries')
    year = models.PositiveIntegerField("Год")
    month = models.PositiveIntegerField("Месяц (1-12)")
    accrued = models.DecimalField("Начислено (₽)", max_digits=12, decimal_places=2, default=0)
    paid = models.DecimalField("Выплачено (₽)", max_digits=12, decimal_places=2, default=0)
    bonus = models.DecimalField("Премия / Подарок (₽)", max_digits=12, decimal_places=2, default=0)
    penalty = models.DecimalField("Штраф / Удержание (₽)", max_digits=12, decimal_places=2, default=0)
    comment = models.TextField("Комментарий", blank=True)
    updated_at = models.DateTimeField("Дата обновления", auto_now=True)

    class Meta:
        unique_together = ('user', 'year', 'month')
        ordering = ['-year', '-month']
        verbose_name = "Зарплата"
        verbose_name_plural = "Зарплаты"

    @property
    def to_pay(self):
        return (self.accrued or 0) + (self.bonus or 0) - (self.penalty or 0) - (self.paid or 0)


class CommissionRule(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='commission_rules')
    work_type = models.CharField("Тип работы", max_length=10, blank=True, null=True, choices=WORK_TYPES)
    percent = models.DecimalField("Процент (%)", max_digits=5, decimal_places=2, default=10.00)
    is_active = models.BooleanField("Активно", default=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='commission_rules_created')
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)

    @classmethod
    def get_percent_for(cls, deal):
        candidates = cls.objects.filter(is_active=True).filter(Q(user=deal.responsible) | Q(user__isnull=True)).filter(Q(work_type=deal.work_type) | Q(work_type__isnull=True) | Q(work_type=''))
        def priority(rule):
            score = 10 if rule.user_id else 0
            score += 1 if rule.work_type else 0
            return -score
        candidates = sorted(candidates, key=priority)
        return candidates[0].percent if candidates else 0

    class Meta:
        verbose_name = "Правило комиссии"
        verbose_name_plural = "Правила комиссий"


class DocumentChecklistItem(models.Model):
    deal = models.ForeignKey(Deal, related_name='checklist', on_delete=models.CASCADE)
    name = models.CharField("Название документа", max_length=255)
    is_required = models.BooleanField("Обязательный", default=True)
    is_received = models.BooleanField("Получен", default=False)
    comment = models.CharField("Комментарий", max_length=255, blank=True, null=True)
    order = models.PositiveIntegerField("Порядок", default=0)
    file = models.ForeignKey('Document', on_delete=models.SET_NULL, null=True, blank=True, related_name='checklist_items')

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
    return f'contracts/{instance.broker.name}/{filename}'

class BrokerContract(models.Model):
    broker = models.ForeignKey(Broker, on_delete=models.CASCADE, related_name='contracts', verbose_name="Брокер")
    contract_number = models.CharField("Номер договора", max_length=50)
    contract_date = models.DateField("Дата договора", default=timezone.now)
    deal = models.ForeignKey(Deal, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Сделка")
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
    deal = models.ForeignKey(Deal, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Сделка")
    invoice_number = models.CharField("Номер счёта", max_length=50)
    invoice_date = models.DateField("Дата счёта", default=timezone.now)
    amount = models.DecimalField("Сумма", max_digits=12, decimal_places=2, default=0.00)
    file = models.FileField("Файл счёта", upload_to=upload_invoice_to, blank=True, null=True)
    is_paid = models.BooleanField("Оплачен", default=False)
    comment = models.TextField("Комментарий", blank=True, null=True)
    created_at = models.DateTimeField("Дата создания записи", auto_now_add=True)

    class Meta:
        verbose_name = "Счёт брокера"
        verbose_name_plural = "Счета брокеров"
        ordering = ['-invoice_date', '-id']

    def __str__(self):
        return f"Счёт №{self.invoice_number} от {self.broker.name}"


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


# ============================================================
#  HR-МОДУЛЬ (КАДРЫ)
# ============================================================

def upload_instruction(instance, filename):
    return f'instructions/{instance.name}/{filename}'

class Position(models.Model):
    name = models.CharField("Название должности", max_length=255)
    description = models.TextField("Описание / Обязанности", blank=True, null=True)
    instruction_file = models.FileField("Должностная инструкция (PDF/DOCX)", upload_to=upload_instruction, blank=True, null=True)
    
    class Meta:
        verbose_name = "Должность"
        verbose_name_plural = "Должности"

    def __str__(self):
        return self.name


class EmployeePosition(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='positions', verbose_name="Сотрудник")
    position = models.ForeignKey(Position, on_delete=models.CASCADE, related_name='employees', verbose_name="Должность")
    is_active = models.BooleanField("Активна", default=True)
    hired_date = models.DateField("Дата приема на должность", default=timezone.now)
    
    is_instructed = models.BooleanField("С инструкцией ознакомлен", default=False)
    instructed_at = models.DateTimeField("Дата ознакомления", blank=True, null=True)

    class Meta:
        verbose_name = "Должность сотрудника"
        verbose_name_plural = "Должности сотрудников"
        unique_together = ('user', 'position')

    def __str__(self):
        return f"{self.user.username} - {self.position.name}"


class Penalty(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='penalties', verbose_name="Сотрудник")
    deal = models.ForeignKey(Deal, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Сделка (если есть)")
    amount = models.DecimalField("Сумма штрафа", max_digits=12, decimal_places=2, default=0.00)
    reason = models.TextField("Причина / Описание")
    date = models.DateField("Дата штрафа", default=timezone.now)
    is_paid = models.BooleanField("Погашен (удержан из ЗП)", default=False)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='penalties_created', verbose_name="Кто выписал")

    class Meta:
        verbose_name = "Штраф"
        verbose_name_plural = "Штрафы"

    def __str__(self):
        return f"Штраф {self.amount} ₽ для {self.user.username}"


# ============================================================
#  ГЛОБАЛЬНЫЕ НАСТРОЙКИ
# ============================================================
class GlobalSettings(models.Model):
    kts_limit = models.DecimalField("Лимит КТС (₽)", max_digits=12, decimal_places=2, default=10000.00, help_text="Если сумма сделки КТС больше этого значения, создается задача")

    declaration_layout_preset = models.CharField(
        "Глобальная раскладка ДТ", 
        max_length=20, 
        choices=UserProfile.DECLARATION_LAYOUT_CHOICES, 
        default='ved'
    )

    class Meta:
        verbose_name = "Глобальные настройки"
        verbose_name_plural = "Глобальные настройки"

    def __str__(self):
        return f"Настройки (Лимит КТС: {self.kts_limit} ₽)"

# ============================================================
#  СПРАВОЧНИК И ТЕСТИРОВАНИЕ
# ============================================================

class ReferenceArticle(models.Model):
    title = models.CharField("Заголовок", max_length=255)
    content = models.TextField("Содержимое (текст)")
    image = models.ImageField("Картинка (опционально)", upload_to='reference/', blank=True, null=True)
    pdf_file = models.FileField("PDF документ (опционально)", upload_to='reference/pdf/', blank=True, null=True)
    
    order = models.PositiveIntegerField("Порядок", default=0)
    is_published = models.BooleanField("Опубликовано", default=True)

    class Meta:
        ordering = ['order', 'title']
        verbose_name = "Статья справочника"
        verbose_name_plural = "Справочник (Статьи)"

    def __str__(self):
        return self.title


class QuestionBlock(models.Model):
    SECTION_CHOICES = (
        ('sec1', 'Раздел 1. Запрос'),
        ('sec2', 'Раздел 2. Подготовка ДТ'),
        ('sec3', 'Раздел 3. Проверка ДТ'),
    )
    section = models.CharField("Раздел", max_length=10, choices=SECTION_CHOICES)
    title = models.CharField("Вопрос", max_length=500)
    description = models.TextField("Пояснение / Текст вопроса", blank=True, null=True)
    order = models.PositiveIntegerField("Порядок", default=0)

    class Meta:
        ordering = ['section', 'order']
        verbose_name = "Вопрос (чек-лист)"
        verbose_name_plural = "Вопросы (чек-листы)"

    def __str__(self):
        return f"[{self.get_section_display()}] {self.title}"


class AnswerOption(models.Model):
    question = models.ForeignKey(QuestionBlock, related_name='answers', on_delete=models.CASCADE, verbose_name="Вопрос")
    label = models.CharField("Текст кнопки", max_length=255)
    answer_type = models.CharField("Тип кнопки", max_length=20, default='default', choices=(
        ('yes', 'Зеленая (Да)'),
        ('no', 'Красная (Нет)'),
        ('info', 'Синяя (Инфо)'),
        ('warn', 'Желтая (Внимание)'),
        ('stop', 'Остановка'),
    ))
    action = models.CharField("Действие (next)", max_length=50, default='next', help_text="next, stop, retry, to_main, goto_ref")
    stop_message = models.TextField("Текст при остановке/предупреждении", blank=True, null=True)
    next_question = models.ForeignKey(QuestionBlock, related_name='next_answers', on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Следующий вопрос (если не next)")
    order = models.PositiveIntegerField("Порядок", default=0)

    class Meta:
        ordering = ['order']
        verbose_name = "Вариант ответа"
        verbose_name_plural = "Варианты ответов"


class QuizQuestion(models.Model):
    title = models.CharField("Вопрос", max_length=500)
    explanation = models.TextField("Пояснение / Текст", blank=True, null=True)
    image = models.ImageField("Картинка (опционально)", upload_to='quiz/', blank=True, null=True)
    
    class Meta:
        verbose_name = "Вопрос теста"
        verbose_name_plural = "Вопросы теста"

    def __str__(self):
        return self.title


class QuizOption(models.Model):
    question = models.ForeignKey(QuizQuestion, related_name='options', on_delete=models.CASCADE, verbose_name="Вопрос")
    text = models.CharField("Текст ответа", max_length=255)
    is_correct = models.BooleanField("Правильный ответ", default=False)

    class Meta:
        verbose_name = "Вариант ответа теста"
        verbose_name_plural = "Варианты ответов теста"

    def __str__(self):
        return f"{self.text} {'(Верно)' if self.is_correct else ''}"


class QuizResult(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='quiz_results', verbose_name="Сотрудник")
    score = models.PositiveIntegerField("Правильных ответов")
    total_questions = models.PositiveIntegerField("Всего вопросов")
    created_at = models.DateTimeField("Дата прохождения", auto_now_add=True)
    details = models.JSONField("Детали ответов", default=dict, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Результат теста"
        verbose_name_plural = "Результаты тестов"

    def __str__(self):
        return f"{self.user.username} — {self.score}/{self.total_questions} ({self.created_at.strftime('%d.%m.%Y')})"

    @property
    def percent(self):
        if self.total_questions == 0: return 0
        return int((self.score / self.total_questions) * 100)

# ============================================================
#  НАСТРОЙКИ РАСКЛАДКИ ДЕКЛАРАЦИИ
# ============================================================

class DeclarationFieldSettings(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='declaration_field_settings', verbose_name="Пользователь")
    field_code = models.CharField("Код графы", max_length=10)
    is_visible = models.BooleanField("Видима", default=True)
    width_span = models.PositiveIntegerField("Ширина (колонок)", default=1, help_text="От 1 до 6")
    order = models.PositiveIntegerField("Порядок", default=0)
    
    class Meta:
        unique_together = ('user', 'field_code')
        ordering = ['order', 'field_code']
        verbose_name = "Настройка графы ДТ"
        verbose_name_plural = "Настройки граф ДТ"

    def __str__(self):
        return f"{self.user.username} — графа {self.field_code}"

# ============================================================
#  ДЕКЛАРАЦИЯ (ДТ)
# ============================================================

class Declaration(models.Model):
    """Таможенная декларация (ДТ)."""
    STATUS_CHOICES = (
        ('draft', 'Черновик'),
        ('filed', 'Подана'),
        ('released', 'Выпущена'),
        ('archived', 'Архив'),
    )

    deal = models.ForeignKey(
        Deal, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='declarations', verbose_name="Сделка"
    )

    index = models.CharField(
        "Индекс декларации", max_length=100, unique=True, blank=True,
        help_text="Для активной: {deal.index}-ДТ. Для черновика: ЧЕРНОВИК-{id}. Для архива: АРХИВ-{номер}"
    )

    status = models.CharField("Статус", max_length=20, choices=STATUS_CHOICES, default='draft')

    declarant = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='declarations', verbose_name="Декларант"
    )
    access_users = models.ManyToManyField(
        User, blank=True, related_name='accessible_declarations',
        verbose_name="Пользователи с доступом"
    )

    # --- Графа 1: Декларация ---
    declaration_type = models.CharField("Тип декларации (графа 1)", max_length=50, blank=True, default="ЭК 10 ЭД")

    # --- Графа 2: Отправитель ---
    sender = models.ForeignKey(
        Company, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='sent_declarations', verbose_name="Отправитель (графа 2)"
    )

    # --- Графа 8: Получатель ---
    receiver = models.ForeignKey(
        Company, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='received_declarations', verbose_name="Получатель (графа 8)"
    )

    # --- Графа 3-7: Общие сведения ---
    forms_count = models.CharField("Формы (графа 3)", max_length=10, blank=True, default="1")
    departure_spec = models.CharField("Отгр. спец. (графа 4)", max_length=255, blank=True)
    total_goods = models.PositiveIntegerField("Всего товаров (графа 5)", default=0)
    total_places = models.PositiveIntegerField("Всего мест (графа 6)", default=0)
    reference_number = models.CharField("Справочный номер (графа 7)", max_length=100, blank=True)

    # --- Графа 9 ---
    fin_responsible = models.ForeignKey(
        Company, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='fin_responsible_declarations',
        verbose_name="Лицо, ответств. за фин. урегулирование (графа 9)"
    )

    # --- Графа 11 ---
    trade_country = models.CharField("Торг. страна (графа 11)", max_length=100, blank=True)

    # --- Графа 12 ---
    total_customs_value = models.DecimalField(
        "Общая таможенная стоимость (графа 12)", max_digits=15, decimal_places=2, default=0
    )

    # --- Графа 14: Декларант ---
    declarant_company = models.ForeignKey(
        Company, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='declarant_declarations',
        verbose_name="Декларант (компания, графа 14)"
    )
    declarant_info = models.CharField("Декларант (текст, графа 14)", max_length=255, blank=True)

    # --- Графа 15-17: Страны ---
    country_departure = models.CharField("Страна отпр./эксп. (графа 15)", max_length=100, blank=True)
    country_origin = models.CharField("Страна происхождения (графа 16)", max_length=100, blank=True)
    country_destination = models.CharField("Страна назначения (графа 17)", max_length=100, blank=True)

    # --- Графа 18, 21: Транспорт ---
    transport_at_departure = models.CharField("Транспорт при отпр./прибытии (графа 18)", max_length=255, blank=True)
    transport_at_border = models.CharField("Активный транспорт на границе (графа 21)", max_length=255, blank=True)

    # --- Графа 19 ---
    containers = models.TextField("Контейнеры (графа 19)", blank=True)

    # --- Графа 20 ---
    delivery_terms = models.CharField("Условия поставки (графа 20)", max_length=100, blank=True)

    # --- Графа 22 ---
    invoice_currency = models.CharField("Валюта счёта (графа 22)", max_length=10, blank=True, default="USD")
    invoice_amount = models.DecimalField(
        "Сумма по счёту (графа 22)", max_digits=15, decimal_places=2, default=0
    )

    # --- Графа 23 ---
    currency_rate = models.DecimalField(
        "Курс валюты (графа 23)", max_digits=15, decimal_places=4, default=0
    )

    # --- Графа 24 ---
    deal_character = models.CharField("Характер сделки (графа 24)", max_length=100, blank=True)

    # --- Графа 25-26 ---
    transport_mode_border = models.CharField("Вид транспорта на границе (графа 25)", max_length=100, blank=True)
    transport_mode_inside = models.CharField("Вид транспорта внутри страны (графа 26)", max_length=100, blank=True)

    # --- Графа 29-30 ---
    customs_office = models.CharField("Орган выезда (графа 29)", max_length=100, blank=True)
    goods_location = models.CharField("Местонахождение товаров (графа 30)", max_length=255, blank=True)

    # --- Графа 54 ---
    place_and_date = models.CharField("Место и дата (графа 54)", max_length=255, blank=True)

    # --- Графа C, D ---
    service_notes = models.TextField("Служебные отметки (графа C)", blank=True)
    completion_info = models.TextField("Завершение таможенного оформления (графа D)", blank=True)

    created_at = models.DateTimeField("Дата создания", auto_now_add=True)
    updated_at = models.DateTimeField("Дата обновления", auto_now=True)

    class Meta:
        verbose_name = "Декларация (ДТ)"
        verbose_name_plural = "Декларации (ДТ)"
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.index:
            if self.deal:
                self.index = f"{self.deal.index}-ДТ"
            else:
                self.index = f"АРХИВ-{self.id or 'NEW'}"
        super().save(*args, **kwargs)
        if self.index == 'АРХИВ-NEW':
            self.index = f"АРХИВ-{self.id}"
            super().save(update_fields=['index'])

    def __str__(self):
        return f"[{self.index}] {self.status}"


class DeclarationItem(models.Model):
    """Товар в декларации (графы 31-47)."""
    declaration = models.ForeignKey(
        Declaration, on_delete=models.CASCADE, related_name='items', verbose_name="Декларация"
    )

    item_number = models.PositiveIntegerField("Номер товара (графа 32)", default=1)
    description = models.TextField("Описание товара (графа 31)", blank=True)
    tnved_code = models.CharField("Код ТН ВЭД (графа 33)", max_length=20, blank=True)
    country_origin = models.CharField("Код страны происхождения (графа 34)", max_length=10, blank=True)
    gross_weight = models.DecimalField(
        "Вес брутто (кг) (графа 35)", max_digits=12, decimal_places=3, default=0
    )
    preferences = models.CharField("Преференции (графа 36)", max_length=100, blank=True)
    procedure = models.CharField("Процедура (графа 37)", max_length=50, blank=True)
    net_weight = models.DecimalField(
        "Вес нетто (кг) (графа 38)", max_digits=12, decimal_places=3, default=0
    )
    quota = models.CharField("Квота (графа 39)", max_length=100, blank=True)
    prev_document = models.CharField("Предшествующий документ (графа 40)", max_length=255, blank=True)
    additional_unit = models.CharField("Доп. единица измерения (графа 41)", max_length=50, blank=True)
    price = models.DecimalField("Цена товара (графа 42)", max_digits=15, decimal_places=2, default=0)
    mos_code = models.CharField("Код МОС (графа 43)", max_length=20, blank=True)
    customs_value = models.DecimalField(
        "Таможенная стоимость (графа 45)", max_digits=15, decimal_places=2, default=0
    )
    stat_value = models.DecimalField(
        "Стат. стоимость (графа 46)", max_digits=15, decimal_places=2, default=0
    )
    quantity = models.DecimalField(
        "Количество", max_digits=15, decimal_places=3, default=0
    )
    unit = models.CharField("Единица измерения", max_length=20, blank=True)

    class Meta:
        verbose_name = "Товар в ДТ"
        verbose_name_plural = "Товары в ДТ"
        ordering = ['item_number']

    def __str__(self):
        return f"Товар {self.item_number}: {self.tnved_code or '—'}"


class DeclarationDocument(models.Model):
    """Документ, привязанный к декларации (графа 44)."""
    declaration = models.ForeignKey(
        Declaration, on_delete=models.CASCADE, related_name='documents', verbose_name="Декларация"
    )
    doc_code = models.CharField("Код документа (графа 44)", max_length=20, blank=True)
    name = models.CharField("Наименование", max_length=255, blank=True)
    number = models.CharField("Номер", max_length=100, blank=True)
    date = models.DateField("Дата", null=True, blank=True)
    related_item = models.ForeignKey(
        DeclarationItem, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='documents', verbose_name="Товар (если привязан)"
    )
    file = models.FileField("Файл", upload_to='declaration_docs/', blank=True, null=True)

    class Meta:
        verbose_name = "Документ ДТ"
        verbose_name_plural = "Документы ДТ"
        ordering = ['id']

    def __str__(self):
        return f"{self.doc_code} — {self.name} ({self.number})"