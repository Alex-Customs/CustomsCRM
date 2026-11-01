from django.contrib import admin
from .models import Position, EmployeePosition, Penalty, Salary, CommissionRule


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
        ('Процент', {'fields': ('percent',)}),
    )

    def save_model(self, request, obj, form, change):
        if not obj.created_by:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = ('name', 'description')


@admin.register(EmployeePosition)
class EmployeePositionAdmin(admin.ModelAdmin):
    list_display = ('user', 'position', 'hired_date', 'is_instructed')
    list_filter = ('position', 'is_instructed')
    search_fields = ('user__username', 'position__name')


@admin.register(Penalty)
class PenaltyAdmin(admin.ModelAdmin):
    list_display = ('user', 'deal', 'amount', 'date', 'reason')
    list_filter = ('user', 'date')
    search_fields = ('user__username', 'reason')