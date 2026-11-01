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