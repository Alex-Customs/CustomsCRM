from django.db import models


class ReferenceArticle(models.Model):
    title = models.CharField("Заголовок", max_length=255)
    content = models.TextField("Содержание")
    image = models.ImageField("Картинка", upload_to='reference/', blank=True, null=True)
    pdf_file = models.FileField("PDF-файл", upload_to='reference_pdf/', blank=True, null=True)
    order = models.PositiveIntegerField("Порядок", default=0)
    is_published = models.BooleanField("Опубликовано", default=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        verbose_name = "Статья справочника"
        verbose_name_plural = "Статьи справочника"
        ordering = ['order', '-created_at']

    def __str__(self):
        return self.title

# ============================================================
# СПРАВОЧНИКИ (для импорта ДТ и ИПС)
# ============================================================

class Country(models.Model):
    code = models.CharField("ISO код", max_length=2, unique=True)
    name = models.CharField("Название", max_length=100)
    name_en = models.CharField("Название (EN)", max_length=100, blank=True)
    is_eaeu = models.BooleanField("ЕАЭС", default=False)

    class Meta:
        ordering = ['name']
        verbose_name = "Страна"
        verbose_name_plural = "Страны"

    def __str__(self):
        return f"{self.code} — {self.name}"


class TNVED(models.Model):
    code = models.CharField("Код ТН ВЭД", max_length=10, unique=True, db_index=True)
    parent_code = models.CharField("Группа (4 знака)", max_length=4, blank=True, db_index=True)
    description = models.TextField("Описание", blank=True)

    # Ставка пошлины — два поля
    duty_rate = models.DecimalField("Пошлина, %", max_digits=6, decimal_places=2, null=True, blank=True)
    duty_rate_text = models.CharField("Пошлина (текст)", max_length=200, blank=True,
                                      help_text="Для комбинированных ставок: «50%, но не менее 1 EUR за 1 кг»")

    vat_rate = models.DecimalField("НДС, %", max_digits=5, decimal_places=2, null=True, blank=True)
    excise_rate = models.DecimalField("Акциз, %", max_digits=5, decimal_places=2, null=True, blank=True)

    is_active = models.BooleanField("Активен", default=True)
    valid_from = models.DateField("Действует с", null=True, blank=True)
    valid_to = models.DateField("Действует до", null=True, blank=True)

    class Meta:
        ordering = ['code']
        verbose_name = "Код ТН ВЭД"
        verbose_name_plural = "ТН ВЭД"
        indexes = [
            models.Index(fields=['parent_code', 'is_active']),
        ]

    def __str__(self):
        return f"{self.code} — {self.description[:50]}"


class CustomsDocument(models.Model):
    code = models.CharField("Код", max_length=5, unique=True)
    name = models.CharField("Название", max_length=255)
    doc_type = models.CharField("Тип", max_length=50, blank=True)

    class Meta:
        ordering = ['code']
        verbose_name = "Вид документа"
        verbose_name_plural = "Виды документов (гр.44)"

    def __str__(self):
        return f"{self.code} — {self.name}"


class CustomsOffice(models.Model):
    code = models.CharField("Код", max_length=8, unique=True)
    name = models.CharField("Название", max_length=255)
    region = models.CharField("Регион", max_length=100, blank=True)

    class Meta:
        ordering = ['code']
        verbose_name = "Таможенный орган"
        verbose_name_plural = "Таможенные органы"

    def __str__(self):
        return f"{self.code} — {self.name}"


class CustomsProcedure(models.Model):
    code = models.CharField("Код", max_length=2, unique=True)
    name = models.CharField("Название", max_length=255)

    class Meta:
        ordering = ['code']
        verbose_name = "Таможенная процедура"
        verbose_name_plural = "Таможенные процедуры"

    def __str__(self):
        return f"{self.code} — {self.name}"