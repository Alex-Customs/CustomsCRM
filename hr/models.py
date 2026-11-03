from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from crm.models import Deal
from core.models import WORK_TYPES

# ============================================================
#  HR-МОДУЛЬ (КАДРЫ)
# ============================================================

def upload_instruction(instance, filename):
    return f'instructions/{instance.name}/{filename}'

class Position(models.Model):
    name = models.CharField("Название должности", max_length=255)
    description = models.TextField("Описание / Обязанности", blank=True, null=True)
    instruction_file = models.FileField("Должностная инструкция (PDF/DOCX)", upload_to=upload_instruction, blank=True, null=True)

    # НОВОЕ ПОЛЕ (для иерархии)
    parent = models.ForeignKey(
        'self', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='children', 
        verbose_name="Подчиняется должности",
        help_text="Укажите должность руководителя (например, для 'Менеджер ВЭД' это 'Заместитель по декларированию')"
    )
    
    class Meta:
        verbose_name = "Должность"
        verbose_name_plural = "Должности"

    def __str__(self):
        return self.name


class EmployeePosition(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='positions', verbose_name="Сотрудник")
    position = models.ForeignKey(Position, on_delete=models.CASCADE, related_name='employees', verbose_name="Должность")
    is_active = models.BooleanField("Активна", default=True)
    hired_date = models.DateField("Дата приема на должность", default=timezone.now)
    
    is_instructed = models.BooleanField("С инструкцией ознакомлен", default=False)
    instructed_at = models.DateTimeField("Дата ознакомления", blank=True, null=True)

    class Meta:
        verbose_name = "Должность сотрудника"
        verbose_name_plural = "Должности сотрудников"
        unique_together = ('user', 'position')

    def __str__(self):
        return f"{self.user.username} - {self.position.name}"


class Penalty(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='penalties', verbose_name="Сотрудник")
    deal = models.ForeignKey(Deal, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Сделка (если есть)")
    amount = models.DecimalField("Сумма штрафа", max_digits=12, decimal_places=2, default=0.00)
    reason = models.TextField("Причина / Описание")
    date = models.DateField("Дата штрафа", default=timezone.now)
    is_paid = models.BooleanField("Погашен (удержан из ЗП)", default=False)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='penalties_created', verbose_name="Кто выписал")

    class Meta:
        verbose_name = "Штраф"
        verbose_name_plural = "Штрафы"

    def __str__(self):
        return f"Штраф {self.amount} ₽ для {self.user.username}"

class Salary(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='salaries')
    year = models.PositiveIntegerField("Год")
    month = models.PositiveIntegerField("Месяц (1-12)")
    accrued = models.DecimalField("Начислено (₽)", max_digits=12, decimal_places=2, default=0)
    paid = models.DecimalField("Выплачено (₽)", max_digits=12, decimal_places=2, default=0)
    bonus = models.DecimalField("Премия / Подарок (₽)", max_digits=12, decimal_places=2, default=0)
    penalty = models.DecimalField("Штраф / Удержание (₽)", max_digits=12, decimal_places=2, default=0)
    comment = models.TextField("Комментарий", blank=True)
    updated_at = models.DateTimeField("Дата обновления", auto_now=True)

    class Meta:
        unique_together = ('user', 'year', 'month')
        ordering = ['-year', '-month']
        verbose_name = "Зарплата"
        verbose_name_plural = "Зарплаты"

    @property
    def to_pay(self):
        return (self.accrued or 0) + (self.bonus or 0) - (self.penalty or 0) - (self.paid or 0)


class CommissionRule(models.Model):
    CALC_TYPE_CHOICES = (
        ('deal', 'Процент от сделки'),
        ('turnover', 'Процент от общего оборота фирмы'),
        ('fixed', 'Фиксированная ставка'),
    )

    # Вместо user делаем привязку к должности (если нужно)
    position = models.ForeignKey('Position', on_delete=models.CASCADE, null=True, blank=True, related_name='commission_rules', verbose_name="Должность")
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='commission_rules', verbose_name="Сотрудник (если персонально)")
    
    work_type = models.CharField("Тип работы", max_length=10, blank=True, null=True, choices=WORK_TYPES)
    
    calc_type = models.CharField("Тип начисления", max_length=20, choices=CALC_TYPE_CHOICES, default='deal')
    percent = models.DecimalField("Процент (%)", max_digits=5, decimal_places=2, default=10.00, help_text="Используется для типов 'Процент от сделки' и 'Процент от оборота'")
    fixed_amount = models.DecimalField("Фиксированная ставка (₽)", max_digits=12, decimal_places=2, default=0.00, help_text="Используется для типа 'Фиксированная ставка'")
    
    is_active = models.BooleanField("Активно", default=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='commission_rules_created')
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)

    class Meta:
        verbose_name = "Правило комиссии"
        verbose_name_plural = "Правила комиссий"

    def __str__(self):
        return f"{self.get_calc_type_display()} - {self.user or self.position or 'Все'}"