from django.contrib import admin
from .models import Declaration, DeclarationItem, DeclarationDocument, DeclarationFieldSettings


@admin.register(Declaration)
class DeclarationAdmin(admin.ModelAdmin):
    list_display = ('index', 'status', 'declarant', 'created_at')
    search_fields = ('index',)
    list_filter = ('status',)


@admin.register(DeclarationFieldSettings)
class DeclarationFieldSettingsAdmin(admin.ModelAdmin):
    list_display = ('user', 'field_code', 'is_visible', 'width_span', 'order')
    list_filter = ('is_visible',)
    search_fields = ('user__username', 'field_code')