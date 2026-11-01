from django.contrib import admin
from .models import Channel, Message


@admin.register(Channel)
class ChannelAdmin(admin.ModelAdmin):
    list_display = ('name', 'channel_type', 'is_active')
    list_filter = ('channel_type', 'is_active')
    search_fields = ('name',)
    fieldsets = (
        ('Основное', {'fields': ('name', 'channel_type', 'is_active')}),
        ('Telegram (напрямую, без Wazzup)', {
            'fields': ('bot_token',),
            'classes': ('collapse',),
        }),
        ('Email (IMAP/SMTP)', {
            'fields': (
                'imap_server', 'imap_port',
                'smtp_server', 'smtp_port',
                'email_login', 'email_password',
            ),
            'classes': ('collapse',),
        }),
        ('Wazzup24 (WhatsApp / Telegram / Avito)', {
            'fields': ('wazzup_api_key', 'wazzup_channel_id'),
            'classes': ('collapse',),
        }),
    )


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'channel', 'direction', 'sender', 'recipient', 'text_preview', 'is_read')
    list_filter = ('channel', 'direction', 'is_read')
    search_fields = ('text', 'sender', 'recipient')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at',)

    def text_preview(self, obj):
        return obj.text[:80] + ('...' if len(obj.text) > 80 else '')
    text_preview.short_description = "Текст"