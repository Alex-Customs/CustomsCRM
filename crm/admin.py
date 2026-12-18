from django.contrib import admin
from django.contrib import messages
from django.utils.html import format_html

from .models import (
    Company, Broker, ContactPerson, Deal, Task, Document,
    CalculationHistory, DealHistory, PipelineStage,
    TaskType, Project, TaskChecklistItem,
    DocumentChecklistItem, StageTaskTemplate,
    BrokerContract, BrokerInvoice, ClosingDocument,
    Service, CompanyService, Supplier, DealPurchase, PurchaseDocument
)
from .services import get_company_by_inn
from core.models import UserProfile, GlobalSettings, Child
from hr.models import Salary, CommissionRule


# ============================================================
#  КОМПАНИИ
# ============================================================
class CompanyServiceInline(admin.TabularInline):
    model = CompanyService
    extra = 1
    autocomplete_fields = ('service',)

@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ('name', 'inn', 'kpp', 'ogrn', 'phone', 'email')
    search_fields = ('name', 'inn', 'ogrn')
    list_filter = ('kpp',)
    change_form_template = "admin/company_change_form.html"
    inlines = [CompanyServiceInline]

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
    list_display = ('name', 'short_name', 'inn', 'director', 'phone', 'email')
    search_fields = ('name', 'inn', 'director')
    list_filter = ('bank_name',)
    fields = ('name', 'short_name', 'inn', 'kpp', 'ogrn', 'director', 'address', 'phone', 'email', 
              'bank_name', 'bank_account', 'bank_corr', 'bank_bik', 'edo',
              'logo', 'signature')

# ============================================================
#  КОНТАКТНЫЕ ЛИЦА
# ============================================================
@admin.register(ContactPerson)
class ContactPersonAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'position', 'company', 'phone', 'email')
    search_fields = ('full_name', 'phone', 'email', 'company__name')
    list_filter = ('company',)


# ============================================================
#  СДЕЛКИ И ВОРОНКА
# ============================================================

@admin.action(description='Пересчитать зарплату по сделкам')
def recalc_salary(modeladmin, request, queryset):
    """Сбрасывает флаг salary_accrued и пересохраняет сделку —
    это триггерит сигнал auto_accrue_salary_on_close в hr/models.py.
    Полезно после добавления закупок в уже закрытую сделку."""
    for deal in queryset:
        if deal.closing_status == 'won':
            deal.salary_accrued = False
            deal.save(update_fields=['salary_accrued'])
            deal.save()  # повторный save() запускает post_save сигнал


@admin.register(Deal)
class DealAdmin(admin.ModelAdmin):
    list_display = (
        'index', 'title', 'company', 'work_type',
        'stage', 'amount', 'margin', 'closing_status',
        'is_paid', 'responsible', 'created_at',
    )
    search_fields = ('index', 'title', 'company__name', 'company__inn')
    list_filter = ('work_type', 'closing_status', 'stage', 'is_paid', 'responsible')
    readonly_fields = ('index', 'created_at')
    date_hierarchy = 'created_at'
    autocomplete_fields = ('company', 'responsible')
    actions = [recalc_salary]

    def margin(self, obj):
        return f"{obj.margin} ₽"
    margin.short_description = 'Маржа'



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

@admin.register(TaskType)
class TaskTypeAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'icon', 'color', 'is_active', 'order')

@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'color', 'is_active', 'order')

@admin.register(TaskChecklistItem)
class TaskChecklistItemAdmin(admin.ModelAdmin):
    list_display = ('task', 'text', 'is_done', 'order')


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
#  ЧЕК-ЛИСТЫ И ШАБЛОНЫ ЗАДАЧ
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
        (None, {'fields': ('stage', 'description')}),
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
#  ПРАЙС-ЛИСТ ДЛЯ НАШИХ УСЛУГ 
# ============================================================

@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ('name', 'work_type', 'default_price', 'unit', 'is_active', 'order')
    list_filter = ('is_active', 'work_type', 'unit')
    search_fields = ('name', 'code', 'description')
    list_editable = ('is_active', 'order')

@admin.register(CompanyService)
class CompanyServiceAdmin(admin.ModelAdmin):
    list_display = ('company', 'service', 'price')
    list_filter = ('company', 'service')
    search_fields = ('company__name', 'service__name')
    autocomplete_fields = ('company', 'service')

# ============================================================
#  ДОБАВЛЕНИЕ СЧЕТОВ
# ============================================================

@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'supplier_type', 'inn', 'phone', 'email', 'is_active')
    list_filter = ('supplier_type', 'is_active')
    search_fields = ('name', 'inn')


class PurchaseDocumentInline(admin.TabularInline):
    model = PurchaseDocument
    extra = 1


@admin.register(DealPurchase)
class DealPurchaseAdmin(admin.ModelAdmin):
    list_display = ('deal', 'purchase_type', 'supplier', 'amount', 'paid', 'created_at')
    list_filter = ('purchase_type', 'paid', 'supplier')
    search_fields = ('deal__index', 'deal__title', 'description', 'invoice_number')
    autocomplete_fields = ('deal', 'supplier')
    inlines = [PurchaseDocumentInline]
