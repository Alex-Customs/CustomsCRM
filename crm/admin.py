from django.contrib import admin
from django.contrib import messages
from django.utils.html import format_html

from .models import (
    Company, Broker, ContactPerson, Deal, Task, Document,
    CalculationHistory, DealHistory, Channel, Message,
    UserProfile, PipelineStage, Salary, CommissionRule, 
    DocumentChecklistItem,
    StageTaskTemplate, BrokerContract, GlobalSettings, 
    QuestionBlock, AnswerOption, QuizQuestion, QuizOption, ReferenceArticle 
)
from .services import get_company_by_inn


# ============================================================
#  КОМПАНИИ
# ============================================================
@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ('name', 'inn', 'kpp', 'ogrn', 'phone', 'email')
    search_fields = ('name', 'inn', 'ogrn')
    list_filter = ('kpp',)
    
    change_form_template = "admin/company_change_form.html"

    def response_change(self, request, obj):
        if "_fetch_inn" in request.POST:
            if not obj.inn:
                self.message_user(request, "У компании не указан ИНН.", messages.ERROR)
                return super().response_change(request, obj)

            data = get_company_by_inn(obj.inn)
            if data:
                obj.name = data.get('name') or obj.name
                obj.kpp = data.get('kpp') or obj.kpp
                obj.ogrn = data.get('ogrn') or obj.ogrn
                obj.save()
                self.message_user(
                    request,
                    f"Данные для «{data.get('name', obj.name)}» успешно загружены!",
                    messages.SUCCESS,
                )
            else:
                self.message_user(
                    request,
                    "Не удалось найти компанию по ИНН в DaData.",
                    messages.ERROR,
                )
            return super().response_change(request, obj)

        return super().response_change(request, obj)


# ============================================================
#  БРОКЕРЫ
# ============================================================
@admin.register(Broker)
class BrokerAdmin(admin.ModelAdmin):
    list_display = ('name', 'inn', 'director', 'phone', 'email')
    search_fields = ('name', 'inn', 'director')
    list_filter = ('bank_name',)


# ============================================================
#  КОНТАКТНЫЕ ЛИЦА
# ============================================================
@admin.register(ContactPerson)
class ContactPersonAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'position', 'company', 'phone', 'email')
    search_fields = ('full_name', 'phone', 'email', 'company__name')
    list_filter = ('company',)


# ============================================================
#  СДЕЛКИ И ВОРОНКИ РЕДАКТОР
# ============================================================
@admin.register(Deal)
class DealAdmin(admin.ModelAdmin):
    list_display = (
        'index', 'title', 'company', 'work_type',
        'stage', 'amount', 'is_paid', 'responsible', 'created_at',
    )
    search_fields = ('index', 'title', 'company__name', 'company__inn')
    list_filter = ('work_type', 'stage', 'is_paid', 'responsible')
    readonly_fields = ('index', 'created_at')
    date_hierarchy = 'created_at'
    autocomplete_fields = ('company', 'responsible')

@admin.register(PipelineStage)
class PipelineStageAdmin(admin.ModelAdmin):
    list_display = ('name', 'order', 'work_type', 'color', 'is_active')
    list_filter = ('is_active', 'work_type')
    list_editable = ('order', 'color', 'is_active')
    ordering = ('work_type', 'order')


# ============================================================
#  ЗАДАЧИ
# ============================================================
@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('description', 'deal', 'assigned_to', 'due_date', 'is_completed')
    search_fields = ('description', 'deal__index', 'deal__title')
    list_filter = ('is_completed', 'assigned_to')
    date_hierarchy = 'due_date'


# ============================================================
#  ДОКУМЕНТЫ
# ============================================================
@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ('doc_type', 'deal', 'uploaded_by', 'uploaded_at')
    search_fields = ('doc_type', 'deal__index', 'file')
    list_filter = ('doc_type', 'uploaded_by')


# ============================================================
#  РЕЕСТР ДОГОВОРОВ
# ============================================================
@admin.register(BrokerContract)
class BrokerContractAdmin(admin.ModelAdmin):
    list_display = ('contract_number', 'broker', 'contract_date', 'deal', 'created_by')
    list_filter = ('broker', 'contract_date')
    search_fields = ('contract_number', 'broker__name', 'deal__index')
    readonly_fields = ('created_at',)


# ============================================================
#  ИСТОРИЯ РАСЧЁТОВ
# ============================================================
@admin.register(CalculationHistory)
class CalculationHistoryAdmin(admin.ModelAdmin):
    list_display = ('deal', 'tnved_code', 'customs_value', 'total_payments', 'created_at')
    search_fields = ('tnved_code', 'deal__index')
    list_filter = ('currency',)
    date_hierarchy = 'created_at'


# ============================================================
#  ИСТОРИЯ ИЗМЕНЕНИЙ
# ============================================================
@admin.register(DealHistory)
class DealHistoryAdmin(admin.ModelAdmin):
    list_display = ('changed_at', 'deal', 'user', 'field_name', 'old_value_short', 'new_value_short')
    search_fields = ('deal__index', 'field_name', 'old_value', 'new_value')
    list_filter = ('field_name', 'user')
    date_hierarchy = 'changed_at'
    readonly_fields = ('changed_at',)

    def old_value_short(self, obj):
        return (obj.old_value or "—")[:50]
    old_value_short.short_description = "Было"

    def new_value_short(self, obj):
        return (obj.new_value or "—")[:50]
    new_value_short.short_description = "Стало"


# ============================================================
#  КАНАЛЫ СВЯЗИ
# ============================================================
@admin.register(Channel)
class ChannelAdmin(admin.ModelAdmin):
    list_display = ('name', 'channel_type', 'is_active')
    list_filter = ('channel_type', 'is_active')
    search_fields = ('name',)

    fieldsets = (
        ('Основное', {
            'fields': ('name', 'channel_type', 'is_active'),
        }),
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


# ============================================================
#  СООБЩЕНИЯ
# ============================================================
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


# ============================================================
#  ПРОФИЛИ ПОЛЬЗОВАТЕЛЕЙ
# ============================================================
@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'theme', 'accent_color')
    list_filter = ('theme',)
    search_fields = ('user__username', 'phone')
    autocomplete_fields = ('user',)


# ============================================================
#  ЗАРПЛАТНЫЙ ПРОЕКТ
# ============================================================
@admin.register(Salary)
class SalaryAdmin(admin.ModelAdmin):
    list_display = ('user', 'year', 'month', 'accrued', 'bonus', 'penalty', 'paid', 'to_pay')
    list_filter = ('year', 'month', 'user')
    search_fields = ('user__username', 'user__first_name', 'user__last_name')
    list_editable = ('accrued', 'paid', 'bonus', 'penalty')

@admin.register(CommissionRule)
class CommissionRuleAdmin(admin.ModelAdmin):
    list_display = ('user', 'work_type', 'percent', 'is_active', 'created_at')
    list_filter = ('is_active', 'work_type', 'user')
    search_fields = ('user__username',)
    list_editable = ('percent', 'is_active')
    
    fieldsets = (
        ('Условия', {
            'fields': ('user', 'work_type', 'is_active'),
            'description': (
                'Если сотрудник не выбран — правило применяется ко всем. '
                'Если тип работы не выбран — ко всем типам.'
            ),
        }),
        ('Процент', {
            'fields': ('percent',),
        }),
    )
    
    def save_model(self, request, obj, form, change):
        if not obj.created_by:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


# ============================================================
#  ЧЕК ЛИСТЫ
# ============================================================
@admin.register(DocumentChecklistItem)
class DocumentChecklistItemAdmin(admin.ModelAdmin):
    list_display = ('deal', 'name', 'is_required', 'is_received', 'file')
    list_filter = ('is_required', 'is_received')
    search_fields = ('name', 'deal__index')

@admin.register(StageTaskTemplate)
class StageTaskTemplateAdmin(admin.ModelAdmin):
    list_display = ('stage', 'description', 'duration', 'unit')
    list_filter = ('stage', 'unit')
    search_fields = ('description',)
    
    fieldsets = (
        (None, {
            'fields': ('stage', 'description')
        }),
        ('Сроки', {
            'fields': ('duration', 'unit'),
            'description': 'Укажите, через сколько времени должна быть выполнена задача'
        }),
        ('Исполнитель', {
            'fields': ('assigned_role',),
            'classes': ('collapse',),
        }),
    )


# ============================================================
#  ТЕСТИРОВАНИЕ (ВОПРОСЫ)
# ============================================================
class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    fk_name = 'question'
    extra = 1

@admin.register(QuestionBlock)
class QuestionBlockAdmin(admin.ModelAdmin):
    list_display = ('title', 'section', 'order')
    list_filter = ('section',)
    inlines = [AnswerOptionInline]


class QuizOptionInline(admin.TabularInline):
    model = QuizOption
    extra = 1

@admin.register(QuizQuestion)
class QuizQuestionAdmin(admin.ModelAdmin):
    list_display = ('title', 'image_preview') # Добавили превью
    inlines = [QuizOptionInline]

    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="height: 50px;" />', obj.image.url)
        return "—"
    image_preview.short_description = "Картинка"


# ============================================================
#  СПРАВОЧНИК (СТАТЬИ)  <- ЕДИНСТВЕННАЯ РЕГИСТРАЦИЯ
# ============================================================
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