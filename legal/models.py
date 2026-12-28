from django.contrib.auth.models import User
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models


def normalize_hs(value):
    """Оставить только цифры кода ТН ВЭД (до 10 знаков)."""
    return ''.join(ch for ch in (value or '') if ch.isdigit())[:10]


def hs_range_bounds(value, upper=False):
    """Привести границу диапазона ТН ВЭД к 10 знакам (префикс 8413 -> 8413000000 / 8413999999)."""
    code = normalize_hs(value)
    if not code:
        return '' if not upper else '9999999999'
    return code.ljust(10, '0') if not upper else code.ljust(10, '9')


class LegalDocument(models.Model):
    """Карточка нормативного акта (стабильная сущность; меняются только редакции)."""

    class DocType(models.TextChoices):
        LAW = 'law', 'Закон'
        CODE = 'code', 'Кодекс'
        GOV_DECREE = 'gov_decree', 'Постановление Правительства'
        PRESIDENT_DECREE = 'president_decree', 'Указ Президента'
        ORDER = 'order', 'Приказ'
        EAEU_DECISION = 'eaeu_decision', 'Решение ЕЭК / КТС / ВАК ЕАЭС'
        TECH_REG = 'tech_reglament', 'Технический регламент'
        FTS_LETTER = 'fts_letter', 'Письмо / разъяснение ФТС'
        OTHER = 'other', 'Иной акт'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Действует'
        REPEALED = 'repealed', 'Утратил силу'
        PROJECT = 'project', 'Проект'

    doc_type = models.CharField("Тип акта", max_length=32, choices=DocType.choices, db_index=True)
    issuer = models.CharField("Орган", max_length=255, db_index=True)
    number = models.CharField("Номер", max_length=64, blank=True, db_index=True)
    date_signed = models.DateField("Дата подписания", null=True, blank=True, db_index=True)
    title = models.TextField("Название")
    status = models.CharField("Статус", max_length=16, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    jurisdiction = models.CharField("Юрисдикция", max_length=16, default='EAEU', db_index=True)
    official_url = models.URLField("Официальная ссылка", blank=True)
    source_hash = models.CharField("Хэш источника", max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Нормативный акт"
        verbose_name_plural = "Нормативные акты"
        ordering = ['-date_signed', '-id']
        indexes = [models.Index(fields=['doc_type', 'number', 'date_signed'])]

    def __str__(self):
        n = f' №{self.number}' if self.number else ''
        d = f' от {self.date_signed:%d.%m.%Y}' if self.date_signed else ''
        return f'{self.get_doc_type_display()}{n}{d} — {self.title[:80]}'


class DocumentVersion(models.Model):
    """Редакция акта: именно версия определяет, какая норма действует на дату."""

    document = models.ForeignKey(LegalDocument, on_delete=models.CASCADE, related_name='versions', verbose_name="Акт")
    version_no = models.PositiveIntegerField("№ редакции", default=1)
    valid_from = models.DateField("Действует с", db_index=True)
    valid_to = models.DateField("Действует по", null=True, blank=True, db_index=True)
    is_current = models.BooleanField("Текущая редакция", default=False, db_index=True)
    amendment_document = models.ForeignKey(
        LegalDocument, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='amendment_versions', verbose_name="Акт-изменитель")
    basis_version = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='derived_versions', verbose_name="На основании редакции")
    original_file = models.FileField("Оригинал", upload_to='legal/%Y/%m/', blank=True)
    note = models.TextField("Примечание", blank=True)

    class Meta:
        verbose_name = "Редакция акта"
        verbose_name_plural = "Редакции актов"
        ordering = ['-valid_from', '-version_no']
        indexes = [models.Index(fields=['document', 'valid_from', 'valid_to'])]

    def __str__(self):
        to = self.valid_to.isoformat() if self.valid_to else 'н.в.'
        return f'{self.document}: ред. с {self.valid_from} по {to}'


class DocumentFragment(models.Model):
    """Единица поиска и цитирования: статья, пункт, подпункт, приложение, строка таблицы."""

    version = models.ForeignKey(DocumentVersion, on_delete=models.CASCADE, related_name='fragments', verbose_name="Редакция")
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='children')
    level = models.CharField("Уровень", max_length=20, db_index=True)
    number = models.CharField("Номер", max_length=64, blank=True, db_index=True)
    title = models.CharField("Заголовок", max_length=500, blank=True)
    path = models.CharField("Путь", max_length=500, blank=True, db_index=True)
    sort_order = models.PositiveIntegerField("Порядок", default=0)
    text = models.TextField("Текст")
    text_plain = models.TextField("Текст (нормализованный)", blank=True)
    search_vector = SearchVectorField(null=True, editable=False)
    # Этап 2 (pgvector): embedding = VectorField(dimensions=1536, null=True, editable=False)

    class Meta:
        verbose_name = "Фрагмент акта"
        verbose_name_plural = "Фрагменты актов"
        ordering = ['sort_order', 'id']
        indexes = [
            GinIndex(fields=['search_vector'], name='legal_frag_sv_gin'),
            GinIndex(fields=['text_plain'], opclasses=['gin_trgm_ops'], name='legal_frag_text_trgm'),
            GinIndex(fields=['path'], opclasses=['gin_trgm_ops'], name='legal_frag_path_trgm'),
            models.Index(fields=['version', 'level', 'number']),
        ]

    def __str__(self):
        return f'{self.version.document}: {self.path or self.number or self.pk}'


class Amendment(models.Model):
    """Фиксация изменения, внесённого актом-изменителем в нужную редакцию/фрагмент."""

    class ChangeType(models.TextChoices):
        AMEND = 'amend', 'Изменение'
        ADD = 'add', 'Дополнение'
        REPEAL = 'repeal', 'Утратил силу'
        REPLACE = 'replace', 'Новая редакция'
        SUSPEND = 'suspend', 'Приостановление'

    target_document = models.ForeignKey(
        LegalDocument, on_delete=models.CASCADE, related_name='amendments_received', verbose_name="Изменяемый акт")
    changer_document = models.ForeignKey(
        LegalDocument, on_delete=models.CASCADE, related_name='amendments_made', verbose_name="Акт-изменитель")
    target_fragment = models.ForeignKey(
        DocumentFragment, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="Изменяемый фрагмент")
    change_type = models.CharField("Тип изменения", max_length=16, choices=ChangeType.choices)
    effective_date = models.DateField("Дата вступления", null=True, blank=True, db_index=True)
    before_text = models.TextField("Было", blank=True)
    after_text = models.TextField("Стало", blank=True)
    summary = models.TextField("Суть изменения", blank=True)

    class Meta:
        verbose_name = "Изменение акта"
        verbose_name_plural = "Изменения актов"
        ordering = ['-effective_date', '-id']


class DocumentRelation(models.Model):
    """Связи 'ссылается / на основании / отменяет / исполняет' между фрагментами и актами."""

    class RelationType(models.TextChoices):
        CITES = 'cites', 'Ссылается'
        BASED_ON = 'based_on', 'На основании'
        REPEALS = 'repeals', 'Утрачивает силу'
        IMPLEMENTS = 'implements', 'Исполняет'
        SEE_ALSO = 'see_also', 'См. также'

    from_fragment = models.ForeignKey(
        DocumentFragment, on_delete=models.CASCADE, related_name='relations_from', verbose_name="От фрагмента")
    to_document = models.ForeignKey(
        LegalDocument, on_delete=models.CASCADE, related_name='relations_to', verbose_name="К акту")
    to_fragment = models.ForeignKey(
        DocumentFragment, null=True, blank=True, on_delete=models.SET_NULL, related_name='relations_to_fragment')
    relation_type = models.CharField("Тип связи", max_length=16, choices=RelationType.choices, db_index=True)

    class Meta:
        verbose_name = "Связь актов"
        verbose_name_plural = "Связи актов"


class LegalNote(models.Model):
    """Комментарии, аналитические записки и подсказки по декларированию."""

    class NoteType(models.TextChoices):
        COMMENT = 'comment', 'Комментарий'
        ANALYTICS = 'analytics', 'Аналитическая записка'
        PRACTICE = 'practice', 'Практика'
        RISK = 'risk', 'Риск'
        CUSTOMS_HINT = 'customs_hint', 'Подсказка по декларированию'

    class Visibility(models.TextChoices):
        PRIVATE = 'private', 'Личная'
        TEAM = 'team', 'Команде'

    document = models.ForeignKey(LegalDocument, on_delete=models.CASCADE, related_name='notes', verbose_name="Акт")
    version = models.ForeignKey(DocumentVersion, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="Редакция")
    fragment = models.ForeignKey(DocumentFragment, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name='notes', verbose_name="Фрагмент")
    note_type = models.CharField("Тип", max_length=20, choices=NoteType.choices, db_index=True)
    body = models.TextField("Текст")
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Автор")
    visibility = models.CharField("Видимость", max_length=16, choices=Visibility.choices, default=Visibility.TEAM)
    needs_review = models.BooleanField("Требует проверки после изменения", default=False)
    created_at = models.DateTimeField("Дата", auto_now_add=True)

    class Meta:
        verbose_name = "Заметка / аналитика"
        verbose_name_plural = "Заметки / аналитика"
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_note_type_display()}: {self.body[:60]}'


class TradeMeasure(models.Model):
    """Мера нетарифного регулирования / разрешительный документ, привязанный к ТН ВЭД и НПА."""

    class Direction(models.TextChoices):
        IMPORT = 'import', 'Импорт'
        EXPORT = 'export', 'Экспорт'
        BOTH = 'both', 'Импорт/экспорт'

    measure_type = models.CharField("Тип меры", max_length=32, db_index=True)
    hs_from = models.CharField("ТН ВЭД с", max_length=10, db_index=True)
    hs_to = models.CharField("ТН ВЭД по", max_length=10, db_index=True)
    country_code = models.CharField("Страна (ISO2, пусто = любая)", max_length=2, blank=True, db_index=True)
    direction = models.CharField("Направление", max_length=8, choices=Direction.choices,
                                 default=Direction.IMPORT, db_index=True)
    condition = models.TextField("Условие", blank=True)
    legal_basis = models.ForeignKey(LegalDocument, on_delete=models.PROTECT,
                                    related_name='measures', verbose_name="Основание (акт)")
    basis_fragment = models.ForeignKey(DocumentFragment, null=True, blank=True, on_delete=models.SET_NULL,
                                       verbose_name="Основание (пункт)")
    required_doc = models.CharField("Требуемый документ", max_length=255, blank=True)
    issuing_body = models.CharField("Орган выдачи", max_length=255, blank=True)
    valid_from = models.DateField("Действует с", null=True, blank=True, db_index=True)
    valid_to = models.DateField("Действует по", null=True, blank=True, db_index=True)

    class Meta:
        verbose_name = "Мера / разрешительный документ"
        verbose_name_plural = "Меры / разрешительные документы"
        ordering = ['measure_type', 'hs_from', 'id']
        indexes = [models.Index(fields=['hs_from', 'hs_to', 'direction', 'country_code'])]

    def matches_hs(self, hs_code: str) -> bool:
        code = normalize_hs(hs_code)
        if not code:
            return False
        lo = hs_range_bounds(self.hs_from)
        hi = hs_range_bounds(self.hs_to, upper=True)
        return lo <= code <= hi

    def __str__(self):
        return f'{self.measure_type}: {self.hs_from}–{self.hs_to} ({self.required_doc or self.legal_basis})'
