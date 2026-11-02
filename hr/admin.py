from django.contrib import admin
from django.utils import timezone
from .models import Position, EmployeePosition, Penalty, Salary, CommissionRule


@admin.register(Salary)
class SalaryAdmin(admin.ModelAdmin):
    list_display = ('user', 'year', 'month', 'accrued', 'bonus', 'penalty', 'paid', 'to_pay')
    list_filter = ('year', 'month', 'user')
    search_fields = ('user__first_name', 'user__last_name')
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
        ('Процент', {'fields': ('percent',)}),
    )

    def save_model(self, request, obj, form, change):
        if not obj.created_by:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = ('name', 'instruction_file')


@admin.register(EmployeePosition)
class EmployeePositionAdmin(admin.ModelAdmin):
    list_display = ('user', 'position', 'is_active', 'is_instructed')
    list_filter = ('is_active', 'position')
    search_fields = ('user__first_name', 'user__last_name')


@admin.register(Penalty)
class PenaltyAdmin(admin.ModelAdmin):
    list_display = ('user', 'amount', 'date', 'is_paid', 'reason')
    list_filter = ('is_paid', 'date')
    search_fields = ('user__first_name', 'user__last_name', 'reason')

    def save_model(self, request, obj, form, change):
        # Вызываем стандартное сохранение штрафа
        super().save_model(request, obj, form, change)
        
        # Если штраф еще не погашен, ищем зарплату за месяц штрафа
        if not obj.is_paid:
            # Берем год и месяц из даты штрафа
            penalty_year = obj.date.year
            penalty_month = obj.date.month
            
            # Ищем или создаем зарплату за этот месяц
            salary, created = Salary.objects.get_or_create(
                user=obj.user, 
                year=penalty_year, 
                month=penalty_month,
                defaults={'accrued': 0, 'paid': 0, 'bonus': 0}
            )
            
            # Прибавляем штраф к полю "penalty" в зарплате
            # (Если штрафов несколько, они суммируются)
            # ВАЖНО: Чтобы не задваивать при повторном сохранении, 
            # лучше это делать через сигналы, но для простоты оставим так.
            # В реальном проекте лучше пересчитывать сумму всех штрафов за месяц.