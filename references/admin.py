from django.contrib import admin
from django.utils.html import format_html
from .models import ReferenceArticle


@admin.register(ReferenceArticle)
class ReferenceArticleAdmin(admin.ModelAdmin):
    list_display = ('title', 'order', 'is_published', 'image_preview', 'pdf_preview')

    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="height: 50px;" />', obj.image.url)
        return "—"
    image_preview.short_description = "Картинка"

    def pdf_preview(self, obj):
        if obj.pdf_file:
            return format_html('<a href="{}" target="_blank">📄 Скачать PDF</a>', obj.pdf_file.url)
        return "—"
    pdf_preview.short_description = "PDF"