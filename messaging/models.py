from django.db import models
from django.contrib.auth.models import User
import datetime
from crm.models import Company, Deal, ContactPerson
import re


class Channel(models.Model):
    CHANNEL_CHOICES = [
        ('telegram', 'Telegram'),
        ('whatsapp', 'WhatsApp'),
        ('email', 'Email'),
        ('avito', 'Avito'),
        ('max', 'Max'),
    ]
    name = models.CharField("Название", max_length=100)
    channel_type = models.CharField("Тип канала", max_length=20, choices=CHANNEL_CHOICES)
    is_active = models.BooleanField("Активен", default=True)

    # Telegram
    bot_token = models.CharField("Токен бота", max_length=255, blank=True, null=True)

    # Email
    imap_server = models.CharField("IMAP сервер", max_length=255, blank=True, null=True)
    imap_port = models.PositiveIntegerField("IMAP порт", default=993)
    smtp_server = models.CharField("SMTP сервер", max_length=255, blank=True, null=True)
    smtp_port = models.PositiveIntegerField("SMTP порт", default=465)
    email_login = models.CharField("Email логин", max_length=255, blank=True, null=True)
    email_password = models.CharField("Email пароль", max_length=255, blank=True, null=True)

    # Wazzup
    wazzup_api_key = models.CharField("Wazzup API ключ", max_length=255, blank=True, null=True)
    wazzup_channel_id = models.CharField("Wazzup ID канала", max_length=100, blank=True, null=True)

    class Meta:
        verbose_name = "Канал связи"
        verbose_name_plural = "Каналы связи"

    def __str__(self):
        return f"{self.name} ({self.get_channel_type_display()})"


class Message(models.Model):
    DIRECTION_CHOICES = [
        ('in', 'Входящее'),
        ('out', 'Исходящее'),
    ]
    channel = models.ForeignKey(Channel, on_delete=models.CASCADE, related_name='messages', verbose_name="Канал")
    direction = models.CharField("Направление", max_length=5, choices=DIRECTION_CHOICES)
    sender = models.CharField("Отправитель", max_length=255)
    recipient = models.CharField("Получатель", max_length=255)
    text = models.TextField("Текст")
    external_id = models.CharField("ID во внешней системе", max_length=255, blank=True, null=True)
    external_chat_id = models.CharField("ID чата во внешней системе", max_length=255, blank=True, null=True)
    chat_type = models.CharField("Тип чата во внешней системе (chatType)", max_length=50, blank=True, null=True)
    contact = models.ForeignKey(ContactPerson, on_delete=models.SET_NULL, null=True, blank=True, related_name='messages', verbose_name="Контакт")
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True, related_name='messages', verbose_name="Компания")
    deal = models.ForeignKey(Deal, on_delete=models.SET_NULL, null=True, blank=True, related_name='messages', verbose_name="Сделка")
    is_read = models.BooleanField("Прочитано", default=False)
    created_at = models.DateTimeField("Дата", auto_now_add=True)
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='sent_messages', verbose_name="Автор (сотрудник)")
    attachments = models.TextField("Вложения (HTML)", blank=True, null=True)
    transcription = models.TextField("Расшифровка голосового", blank=True)
    transcription_error = models.CharField("Ошибка расшифровки", max_length=255, blank=True)
    is_rejected = models.BooleanField("Отклонено", default=False)
    no_reply_needed = models.BooleanField("Не требует ответа", default=False)

    class Meta:
        verbose_name = "Сообщение"
        verbose_name_plural = "Сообщения"
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_direction_display()}] {self.text[:50]}"

    @property
    def clean_text(self):
        text = self.text or ''
        # Убираем блоки "From:/Sent:/To:" в начале (если дублируются)
        # и всё после "Original Message"
        for marker in ['-----Original Message-----', '\nFrom:', '\nОт:']:
            if marker in text:
                text = text.split(marker)[0]
        return text.strip()

# ============================================================
#  ВНУТРЕННИЕ ЧАТЫ СОТРУДНИКОВ
# ============================================================

class InternalChat(models.Model):
    CHAT_TYPES = (
        ('general', 'Общий чат'),
        ('direct', 'Личный чат'),
    )
    chat_type = models.CharField("Тип чата", max_length=10, choices=CHAT_TYPES, default='direct')
    participants = models.ManyToManyField(User, related_name='internal_chats', verbose_name="Участники")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Внутренний чат"
        verbose_name_plural = "Внутренние чаты"

    def __str__(self):
        if self.chat_type == 'general':
            return "Общий чат сотрудников"
        names = [u.username for u in self.participants.all()]
        return f"Чат: {', '.join(names)}"


class InternalMessage(models.Model):
    chat = models.ForeignKey(InternalChat, on_delete=models.CASCADE, related_name='messages', verbose_name="Чат")
    sender = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name="Отправитель")
    text = models.TextField("Сообщение")
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField("Прочитано", default=False)

    class Meta:
        verbose_name = "Внутреннее сообщение"
        verbose_name_plural = "Внутренние сообщения"
        ordering = ['created_at']

    def __str__(self):
        return f"{self.sender.username}: {self.text[:30]}"