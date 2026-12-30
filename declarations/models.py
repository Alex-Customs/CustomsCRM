import uuid

from django.db import models
from django.contrib.auth.models import User
from crm.models import Deal, Company
from core.models import UserProfile

# ============================================================
#  ДЕКЛАРАЦИЯ (ДТ)
# ============================================================

DOCUMENT_KIND_CHOICES = (
    ('dt',       'ДТ (ESADout_CU)'),
    ('dts',      'ДТС (DTSout_CU)'),
    ('kts',      'КТС (KTSout_CU)'),
    ('kdt',      'КДТ (KDTout_CU)'),
    ('decision', 'Решение об изменении (DeclChangeDecision)'),
    ('permit',   'Разрешение на изменение (PermitChangeData)'),
    ('pi',       'Припасы (ESADoutP)'),
)


def new_document_id():
    """Уникальный DocumentID для нового электронного документа."""
    return str(uuid.uuid4())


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

    # --- Версионирование и происхождение ---
    parent = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='versions', verbose_name="Предыдущая версия"
    )
    version = models.PositiveIntegerField("Версия", default=1)
    document_kind = models.CharField(
        "Вид документа", max_length=10, choices=DOCUMENT_KIND_CHOICES, default='dt'
    )
    source_document_id = models.CharField(
        "DocumentID исходного XML", max_length=64, blank=True, db_index=True
    )
    ref_document_id = models.CharField(
        "RefDocumentID (ссылка на исходный документ)", max_length=64, blank=True, db_index=True
    )
    source_file = models.FileField(
        "Исходный XML", upload_to='declaration_xml/', blank=True, null=True
    )

    # --- Технологические реквизиты, обязательные для XML ФТС ---
    document_id = models.CharField(
        "DocumentID", max_length=64, blank=True, default=new_document_id
    )
    edoc_code = models.CharField(
        "Код электронного документа", max_length=20, blank=True, default='R.036'
    )
    edoc_datetime = models.DateTimeField(
        "Дата и время создания документа", null=True, blank=True
    )
    customs_mode_code = models.CharField(
        "Код таможенной процедуры (гр. 1)", max_length=2, blank=True, default='10'
    )
    electronic_sign = models.CharField(
        "Признак электронной ДТ (гр. 1)", max_length=2, blank=True, default='ЭД'
    )

    # --- Данные о выпуске (из GTDoutCustomsMark) ---
    gtd_number = models.CharField("Номер ДТ", max_length=30, blank=True, db_index=True)
    gtd_date = models.DateField("Дата регистрации ДТ", null=True, blank=True)
    customs_code = models.CharField("Код таможенного органа", max_length=8, blank=True)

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
        if not self.document_id:
            self.document_id = new_document_id()
        if not self.index:
            if self.parent:
                base = self.parent.index
                self.index = f"{base}-v{self.version}"
            elif self.gtd_number:
                suffix = self.gtd_date.strftime('%d%m%y') if self.gtd_date else 'ИМПОРТ'
                self.index = f"{self.gtd_number}/{suffix}"
            elif self.deal:
                self.index = f"{self.deal.index}-ДТ"
            else:
                self.index = f"АРХИВ-{self.id or 'NEW'}"
            # Если индекс уже занят (повторный импорт), добавляем версию.
            if Declaration.objects.filter(index=self.index).exclude(pk=self.pk).exists():
                self.index = f"{self.index}-v{self.version}"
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


class CustomsDocument(models.Model):
    """Электронный документ таможенного пакета (ДТС, КТС, припасы, маркер выпуска)."""
    declaration = models.ForeignKey(
        Declaration, on_delete=models.CASCADE,
        related_name='customs_documents', verbose_name="Декларация"
    )
    kind = models.CharField(
        "Вид документа", max_length=10,
        choices=DOCUMENT_KIND_CHOICES + (('mark', 'Маркер выпуска'),), default='dts'
    )
    document_id = models.CharField("DocumentID", max_length=64, blank=True, db_index=True)
    document_mode_id = models.CharField("DocumentModeID", max_length=20, blank=True)
    xml_file = models.FileField(
        "XML документа", upload_to='declaration_xml/', blank=True, null=True
    )
    raw_xml = models.TextField("Исходный XML", blank=True)
    created_at = models.DateTimeField("Дата загрузки", auto_now_add=True)

    class Meta:
        verbose_name = "Документ таможенного пакета"
        verbose_name_plural = "Документы таможенного пакета"
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.get_kind_display()} ({self.document_id or 'без ID'})"

# ============================================================
#  НАСТРОЙКИ РАСКЛАДКИ ДЕКЛАРАЦИИ
# ============================================================

class DeclarationGraphExplanation(models.Model):
    """Общее пояснение к графе ДТ (для всех деклараций)."""

    graph_code = models.CharField(
        "Код графы", max_length=10, unique=True, db_index=True
    )
    title = models.CharField("Заголовок", max_length=200, blank=True)
    text = models.TextField("Текст пояснения", blank=True)
    updated_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='declaration_graph_explanations', verbose_name="Изменил"
    )
    updated_at = models.DateTimeField("Дата изменения", auto_now=True)

    class Meta:
        verbose_name = "Пояснение к графе ДТ"
        verbose_name_plural = "Пояснения к графам ДТ"
        ordering = ['graph_code']

    def __str__(self):
        return f"Пояснение к графе {self.graph_code}"


class DeclarationGraphAttachment(models.Model):
    """Вложение (картинка/файл) к пояснению графы ДТ."""

    declaration = models.ForeignKey(
        Declaration, on_delete=models.CASCADE, null=True, blank=True,
        related_name='graph_attachments', verbose_name="Декларация (устар.)"
    )
    explanation = models.ForeignKey(
        DeclarationGraphExplanation, on_delete=models.CASCADE,
        null=True, blank=True, related_name='attachments',
        verbose_name="Пояснение к графе"
    )
    graph_code = models.CharField("Код графы", max_length=10, db_index=True)
    file = models.FileField("Файл", upload_to='declaration_graphs/%Y/%m/')
    original_name = models.CharField("Имя файла", max_length=255, blank=True)
    content_type = models.CharField("Тип", max_length=100, blank=True)
    uploaded_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='declaration_graph_attachments', verbose_name="Загрузил"
    )
    created_at = models.DateTimeField("Дата", auto_now_add=True)

    class Meta:
        verbose_name = "Вложение пояснения графы ДТ"
        verbose_name_plural = "Вложения пояснений граф ДТ"
        ordering = ['created_at']

    @property
    def is_image(self):
        ct = (self.content_type or '').lower()
        name = (self.original_name or self.file.name or '').lower()
        return ct.startswith('image/') or name.rsplit('.', 1)[-1] in {'jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg'}

    @property
    def filename(self):
        return self.original_name or (self.file.name.rsplit('/', 1)[-1] if self.file else '')

    def __str__(self):
        return f"Графа {self.graph_code}: {self.filename}"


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
#  КУРСЫ ВАЛЮТ (для автоматического заполнения графы 23)
# ============================================================

class CurrencyRate(models.Model):
    """Официальный курс валюты ЦБ РФ на дату.

    Значение ``rate`` — рублей за 1 единицу валюты (уже с учётом nominal).
    """
    code = models.CharField(
        "Код валюты (ISO A3)", max_length=3, db_index=True
    )
    num_code = models.CharField("Цифровой код", max_length=3, blank=True)
    nominal = models.PositiveIntegerField("Номинал", default=1)
    date = models.DateField("Дата курса", db_index=True)
    rate = models.DecimalField(
        "Курс за 1 единицу", max_digits=20, decimal_places=8
    )
    source = models.CharField(
        "Источник", max_length=20, default='cbr',
        help_text="cbr — официальный сайт ЦБ РФ, manual — введён вручную"
    )

    class Meta:
        verbose_name = "Курс валюты"
        verbose_name_plural = "Курсы валют"
        ordering = ['-date', 'code']
        constraints = [
            models.UniqueConstraint(
                fields=['code', 'date'], name='unique_currency_rate_code_date'
            )
        ]

    def __str__(self):
        return f"{self.code} = {self.rate} ₽ ({self.date:%d.%m.%Y})"

    @classmethod
    def get_rate(cls, code: str, on_date=None):
        """Ближайший доступный курс не позже указанной даты."""
        from django.utils import timezone

        code = (code or '').strip().upper()
        if not code or code == 'RUB':
            return None
        if on_date is None:
            on_date = timezone.localdate()
        return (
            cls.objects.filter(code=code, date__lte=on_date)
            .order_by('-date')
            .first()
        )