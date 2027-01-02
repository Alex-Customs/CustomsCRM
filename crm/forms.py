from django import forms
from django.contrib.auth.models import User
from django.db.models import Q

from .models import (
    Task, Document, Deal, Company, ContactPerson, PipelineStage,
    BrokerContract, Broker, BrokerInvoice, ClosingDocument,
    Service, Project, DealLink,
)
from core.models import UserProfile, GlobalSettings, Child, WORK_TYPES
from hr.models import (
    Salary, CommissionRule, Position, EmployeePosition, Penalty
)

class UserChoiceField(forms.ModelChoiceField):
    """Поле выбора пользователя, которое показывает ФИО вместо логина."""
    def label_from_instance(self, obj):
        return obj.get_full_name() or obj.username

class TaskForm(forms.ModelForm):
    assigned_to = UserChoiceField(
        queryset=User.objects.filter(is_active=True),
        label="Исполнитель",
        widget=forms.Select(attrs={'class': 'form-input'})
    )
    deal = forms.ModelChoiceField(
        queryset=Deal.objects.all(),
        required=False,
        label="Сделка (необязательно)",
        widget=forms.Select(attrs={'class': 'form-input'}),
        empty_label="— Без сделки (личная) —"
    )

    class Meta:
        model = Task
        fields = ['description', 'due_date', 'task_type', 'assigned_to',
                  'deal', 'project', 'parent', 'is_personal', 'is_completed',
                  'result', 'file', 'image', 'recurrence']
        widgets = {
            'description': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Что нужно сделать?'}),
            'due_date': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'task_type': forms.Select(attrs={'class': 'form-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'assigned_to' in self.fields:
            self.fields['assigned_to'].empty_label = "— Выберите сотрудника —"
        if 'recurrence' in self.fields:
            self.fields['recurrence'].required = False

class TaskEditForm(forms.ModelForm):
    assigned_to = UserChoiceField(
        queryset=User.objects.filter(is_active=True),
        label="Исполнитель",
        widget=forms.Select(attrs={'class': 'form-input'})
    )

    class Meta:
        model = Task
        fields = ['description', 'due_date', 'task_type', 'assigned_to',
                  'deal', 'project', 'parent', 'is_personal', 'is_completed',
                  'result', 'file', 'image', 'recurrence']
        widgets = {
            'description': forms.TextInput(attrs={'class': 'form-input'}),
            'due_date': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'task_type': forms.Select(attrs={'class': 'form-input'}),
            'assigned_to': forms.Select(attrs={'class': 'form-input'}),
            'deal': forms.Select(attrs={'class': 'form-input'}),
            'result': forms.Textarea(attrs={'class': 'form-input', 'rows': 3}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
            'image': forms.FileInput(attrs={'class': 'form-input'}),
            'recurrence': forms.Select(attrs={'class': 'form-input'}),
        }
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['deal'].required = False
        self.fields['is_personal'].required = False
        self.fields['is_completed'].required = False
        self.fields['result'].required = False
        if 'recurrence' in self.fields:
            self.fields['recurrence'].required = False
        if 'project' in self.fields:
            self.fields['project'].empty_label = "— Без проекта —"
        if 'parent' in self.fields:
            self.fields['parent'].empty_label = "— Без родительской задачи —"
        if 'assigned_to' in self.fields and hasattr(self.fields['assigned_to'], 'empty_label'):
            self.fields['assigned_to'].empty_label = "— Выберите сотрудника —"

class ProjectForm(forms.ModelForm):
    color_hex = forms.CharField(
        label="Цвет (HEX)",
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '#4CAF50'}),
    )

    class Meta:
        model = Project
        fields = ['name', 'description', 'goal', 'color', 'status', 'start_date', 'end_date']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 3}),
            'goal': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
            'color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color', 'style': 'width: 80px; height: 40px; padding: 4px;'}),
            'status': forms.Select(attrs={'class': 'form-input'}),
            'start_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'end_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
        }

    def save(self, commit=True):
        project = super().save(commit=False)
        color_hex = (self.cleaned_data.get('color_hex') or '').strip()
        if color_hex:
            project.color = color_hex
        if commit:
            project.save()
        return project


class DocumentForm(forms.ModelForm):
    DOC_TYPES = (
        ('invoice', 'Инвойс'),
        ('contract', 'Договор'),
        ('packing', 'Упаковочный лист'),
        ('transport', 'Транспортные документы'),
        ('certificate', 'Сертификат'),
        ('other', 'Другое'),
    )
    doc_type = forms.ChoiceField(
        choices=DOC_TYPES,
        label="Тип документа",
        widget=forms.Select(attrs={'class': 'form-input'})
    )

    class Meta:
        model = Document
        fields = ['doc_type', 'file']
        widgets = {
            'doc_type': forms.Select(attrs={'class': 'form-input'}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
        }

class CalculationForm(forms.Form):
    tnved_code = forms.CharField(label="Код ТН ВЭД", max_length=20, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '8471300000'}))
    customs_value = forms.FloatField(label="Таможенная стоимость", widget=forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'placeholder': '0.00'}))
    currency = forms.ChoiceField(choices=[("RUB", "RUB"), ("USD", "USD"), ("EUR", "EUR"), ("CNY", "CNY")], label="Валюта", widget=forms.Select(attrs={'class': 'form-input'}))
    weight_kg = forms.FloatField(label="Вес (кг)", required=False, initial=0, widget=forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'placeholder': '0'}))
    duty_type = forms.ChoiceField(choices=[("ad_valorem", "Адвалорная"), ("specific", "Специфическая")], label="Тип пошлины", widget=forms.Select(attrs={'class': 'form-input'}))
    duty_rate = forms.FloatField(label="Ставка пошлины", widget=forms.NumberInput(attrs={'class': 'form-input', 'step': '0.0001', 'placeholder': '0.05'}))
    vat_rate = forms.FloatField(label="Ставка НДС", initial=0.22, widget=forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'placeholder': '0.22'}))

class DealForm(forms.ModelForm):
    responsible = UserChoiceField(
        queryset=User.objects.filter(is_active=True),
        label="Ответственный",
        widget=forms.Select(attrs={'class': 'form-input'})
    )
    class Meta:
        model = Deal
        fields = ['title', 'company', 'work_type', 'amount', 'responsible', 'broker', 'start_date', 'end_date']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Например: Импорт оборудования'}),
            'company': forms.Select(attrs={'class': 'form-input select2'}),
            'work_type': forms.Select(attrs={'class': 'form-input'}),
            'amount': forms.NumberInput(attrs={'class': 'form-input', 'placeholder': '0.00', 'step': '0.01'}),
            'responsible': forms.Select(attrs={'class': 'form-input'}),
            'broker': forms.Select(attrs={'class': 'form-input'}),
            'start_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'end_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['work_type'].choices = [('', '— Выберите тип работы —')] + list(WORK_TYPES)
        self.fields['company'].empty_label = "— Выберите компанию —"
        self.fields['amount'].widget.attrs.pop('currency', None)
        self.fields['broker'].empty_label = "— Выберите брокера —"
        self.fields['broker'].required = False  # необязательный

    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount is not None and amount < 0:
            raise forms.ValidationError("Сумма не может быть отрицательной.")
        return amount

class DealEditForm(forms.ModelForm):
    responsible = UserChoiceField(
        queryset=User.objects.filter(is_active=True),
        label="Ответственный",
        widget=forms.Select(attrs={'class': 'form-input'})
    )
    class Meta:
        model = Deal
        fields = ['title', 'company', 'work_type', 'amount', 'responsible', 
                  'stage_ref', 'dt_number', 'start_date', 'end_date',
                  'result_code', 'security_amount', 'security_deadline',
                  'payment_type', 'is_paid', 'payment_date', 'broker', 'contract_number', 'contract_date', 'notes']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input'}),
            'company': forms.Select(attrs={'class': 'form-input'}),
            'broker': forms.Select(attrs={'class': 'form-input'}),
            'work_type': forms.Select(attrs={'class': 'form-input'}),
            'amount': forms.TextInput(attrs={'class': 'form-input', 'inputmode': 'decimal'}),
            'responsible': forms.Select(attrs={'class': 'form-input'}),
            'stage_ref': forms.Select(attrs={'class': 'form-input'}),
            'dt_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '10702000/250125/0001234'}),
            'start_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'end_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'result_code': forms.Select(attrs={'class': 'form-input'}),
            'security_amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'security_deadline': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'payment_type': forms.Select(attrs={'class': 'form-input'}),
            'is_paid': forms.CheckboxInput(attrs={'style': 'width: 20px; height: 20px;'}),
            'payment_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'contract_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Номер договора'}),
            'contract_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'notes': forms.Textarea(attrs={
                'rows': 5,
                'class': 'form-input',
                'placeholder': 'Что было по сделке: вводные, договорённости, что уже сделано, риски...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['work_type'].choices = [('', '— Выберите тип работы —')] + list(WORK_TYPES)
        self.fields['stage_ref'].queryset = PipelineStage.objects.filter(is_active=True).order_by('order')
        self.fields['company'].empty_label = "— Выберите компанию —"
        self.fields['stage_ref'].empty_label = "— Выберите этап —"
        self.fields['result_code'].empty_label = "— Выберите код —"
        self.fields['stage_ref'].required = False
        self.fields['start_date'].required = False
        self.fields['end_date'].required = False

    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount is not None and amount < 0:
            raise forms.ValidationError("Сумма не может быть отрицательной.")
        return amount

class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactPerson
        fields = ['full_name', 'position', 'phone', 'email']
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Иванов Иван'}),
            'position': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Генеральный директор'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '+7 900 000-00-00'}),
            'email': forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'email@company.ru'}),
        }

class CompanyForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = [
            'name', 'short_name', 'inn', 'kpp', 'ogrn', 'legal_address',
            'email', 'phone', 'website', 'edo',
            'authorized_person', 'authorized_person_initials', 'authorized_position',
            'bank_name', 'bank_account', 'bank_corr', 'bank_bik',
            'notes_for_declarants', 'notes_for_management',
            'dadata_status', 'fts_login', 'fts_password', 'fts_login_type',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'ООО «Ромашка»'}),
            'short_name': forms.TextInput(attrs={'placeholder': 'ООО «Ромашка»'}),
            'inn': forms.TextInput(attrs={'placeholder': '7707083893', 'maxlength': '12'}),
            'kpp': forms.TextInput(attrs={'placeholder': '770701001', 'maxlength': '9'}),
            'ogrn': forms.TextInput(attrs={'placeholder': '1027700132195', 'maxlength': '15'}),
            'legal_address': forms.TextInput(attrs={'placeholder': 'г. Москва, ул. Ленина, д. 1'}),
            'email': forms.EmailInput(attrs={'placeholder': 'info@company.ru'}),
            'phone': forms.TextInput(attrs={'placeholder': '+7 900 000-00-00'}),
            'website': forms.URLInput(attrs={'placeholder': 'https://company.ru'}),
            'edo': forms.TextInput(attrs={'placeholder': 'Диадок / СБИС'}),
            'authorized_person': forms.TextInput(attrs={'placeholder': 'Иванов Иван Иванович'}),
            'authorized_person_initials': forms.TextInput(attrs={'placeholder': 'И.И. Иванов'}),
            'authorized_position': forms.TextInput(attrs={'placeholder': 'Генеральный директор'}),
            'bank_name': forms.TextInput(attrs={'placeholder': 'ПАО СБЕРБАНК'}),
            'bank_account': forms.TextInput(attrs={'placeholder': '40702810000000000000'}),
            'bank_corr': forms.TextInput(attrs={'placeholder': '30101810400000000225'}),
            'bank_bik': forms.TextInput(attrs={'placeholder': '044525225'}),
            'notes_for_declarants': forms.Textarea(attrs={'rows': 3}),
            'notes_for_management': forms.Textarea(attrs={'rows': 3}),
            'fts_login_type': forms.Select(attrs={'class': 'form-input'}),
            'fts_login': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Введите логин ФТС', 'autocomplete': 'off'}),
            'fts_password': forms.PasswordInput(attrs={'class': 'form-input', 'placeholder': 'Введите пароль ФТС', 'autocomplete': 'new-password'}),
        }

    def clean_inn(self):
        inn = (self.cleaned_data.get('inn') or '').strip()
        if inn and not (len(inn) in (10, 12) and inn.isdigit()):
            raise forms.ValidationError("ИНН должен содержать 10 или 12 цифр.")
        return inn

    def clean_kpp(self):
        kpp = (self.cleaned_data.get('kpp') or '').strip()
        if kpp and not (len(kpp) == 9 and kpp.isdigit()):
            raise forms.ValidationError("КПП должен содержать 9 цифр.")
        return kpp

    def clean_ogrn(self):
        ogrn = (self.cleaned_data.get('ogrn') or '').strip()
        if ogrn and not (len(ogrn) in (13, 15) and ogrn.isdigit()):
            raise forms.ValidationError("ОГРН должен содержать 13 или 15 цифр.")
        return ogrn

    # --- НОВЫЙ МЕТОД ДЛЯ ЗАЩИТЫ ОТ ДУБЛЕЙ ---
    def clean(self):
        cleaned_data = super().clean()
        name = cleaned_data.get('name')
        inn = cleaned_data.get('inn')

        # 1. Проверка на дубль по названию
        if name:
            name = name.strip()
            # Ищем клиентов с таким же названием (без учета регистра)
            qs = Company.objects.filter(name__iexact=name)
            # Если мы редактируем существующего клиента, исключаем его самого
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            
            if qs.exists():
                self.add_error('name', 'Клиент с таким названием уже существует.')

        # 2. Проверка на дубль по ИНН
        if inn:
            inn = inn.strip()
            qs = Company.objects.filter(inn=inn)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            
            if qs.exists():
                self.add_error('inn', 'Клиент с таким ИНН уже существует.')

        return cleaned_data

class BrokerContractForm(forms.ModelForm):
    class Meta:
        model = BrokerContract
        fields = ['broker', 'company', 'contract_number', 'contract_date', 'deal', 'comment', 'file']
        widgets = {
            'broker': forms.Select(attrs={'class': 'form-input'}),
            'company': forms.Select(attrs={'class': 'form-input'}),
            'contract_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '15/2026'}),
            'contract_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'deal': forms.Select(attrs={'class': 'form-input'}),
            'comment': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['deal'].required = False # <--- Делаем сделку необязательной
        self.fields['deal'].empty_label = "— Без привязки к сделке (архив) —" # <--- Русский текст
        self.fields['broker'].empty_label = "— Выберите брокера —" # <--- Русский текст

class BrokerInvoiceForm(forms.ModelForm):
    services = forms.ModelMultipleChoiceField(
        queryset=Service.objects.filter(is_active=True).order_by('order', 'name'),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'services-checkbox'}),
        required=False,
        label="Услуги (если счёт по прайсу)"
    )
    deals = forms.ModelMultipleChoiceField(
        queryset=Deal.objects.select_related('company').order_by('-created_at'),
        widget=forms.SelectMultiple(attrs={'class': 'form-input', 'size': '8'}),
        required=False,
        label="Сделки (можно выбрать несколько для общего счёта)"
    )
    
    class Meta:
        model = BrokerInvoice
        fields = ['broker', 'contract', 'deal', 'deals', 'company', 'invoice_number', 'invoice_date', 'amount', 'services', 'file', 'is_paid', 'comment']
        widgets = {
            'broker': forms.Select(attrs={'class': 'form-input'}),
            'contract': forms.Select(attrs={'class': 'form-input'}),
            'deal': forms.Select(attrs={'class': 'form-input'}),
            'company': forms.Select(attrs={'class': 'form-input'}),
            'invoice_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Например: 1'}),
            'invoice_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
            'is_paid': forms.CheckboxInput(attrs={'style': 'width: 20px; height: 20px;'}),
            'comment': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['broker'].empty_label = "— Автоматически по договору —"
        self.fields['broker'].required = False
        self.fields['contract'].empty_label = "— Автоматически по сделке / компании —"
        self.fields['contract'].required = False
        self.fields['deal'].empty_label = "— Без привязки к сделке —"
        self.fields['deal'].required = False
        self.fields['deal'].label = "Основная сделка (legacy)"
        self.fields['company'].empty_label = "— Без привязки к компании —"
        self.fields['company'].required = False
        self.fields['deals'].help_text = "Удерживайте Ctrl, чтобы выбрать несколько сделок одного клиента. Сумма счёта подставится автоматически при создании из журнала работ."
        if self.instance and self.instance.pk:
            selected = list(self.instance.deals.values_list('pk', flat=True))
            if self.instance.deal_id and self.instance.deal_id not in selected:
                selected.insert(0, self.instance.deal_id)
            self.fields['deals'].initial = selected

    def clean(self):
        cleaned = super().clean()
        selected = list(cleaned.get('deals') or [])
        primary = cleaned.get('deal')
        if primary and primary not in selected:
            selected.append(primary)
        companies = {d.company_id for d in selected if d.company_id}
        if len(companies) > 1:
            self.add_error('deals', 'Для одного счёта выберите сделки одного клиента.')
        return cleaned


class DealLinkForm(forms.ModelForm):
    """Форма добавления/редактирования связи между сделками."""

    class Meta:
        model = DealLink
        fields = ['from_deal', 'to_deal', 'relation_type', 'comment']
        widgets = {
            'from_deal': forms.Select(attrs={'class': 'form-input'}),
            'to_deal': forms.Select(attrs={'class': 'form-input'}),
            'relation_type': forms.Select(attrs={'class': 'form-input'}),
            'comment': forms.Textarea(attrs={'class': 'form-input', 'rows': 2, 'placeholder': 'Пояснение к связи'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['from_deal'].empty_label = "— Выберите сделку —"
        self.fields['to_deal'].empty_label = "— Выберите сделку —"
        self.fields['comment'].required = False

    def clean(self):
        cleaned = super().clean()
        a, b = cleaned.get('from_deal'), cleaned.get('to_deal')
        if a and b and a.pk == b.pk:
            raise forms.ValidationError("Нельзя связать сделку саму с собой.")
        if a and b:
            rtype = cleaned.get('relation_type')
            qs = DealLink.objects.filter(relation_type=rtype).filter(
                Q(from_deal=a, to_deal=b) | Q(from_deal=b, to_deal=a)
            )
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("Такая связь между этими сделками уже существует.")
        return cleaned

class ClosingDocumentForm(forms.ModelForm):
    class Meta:
        model = ClosingDocument
        fields = ['company', 'deal', 'doc_type', 'doc_number', 'doc_date', 'amount', 'file', 'comment']
        widgets = {
            'company': forms.Select(attrs={'class': 'form-input'}),
            'deal': forms.Select(attrs={'class': 'form-input'}),
            'doc_type': forms.Select(attrs={'class': 'form-input'}),
            'doc_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'А-123'}),
            'doc_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
            'comment': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }

class SalaryForm(forms.ModelForm):
    class Meta:
        model = Salary
        fields = ['accrued', 'paid', 'bonus', 'penalty', 'comment']
        widgets = {
            'accrued': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'paid': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'bonus': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'penalty': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'comment': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }

# ВАЖНО: Формы ниже (Position, EmployeePosition и т.д.) относятся к модулю HR. 
# Мы оставляем их здесь, чтобы не сломать импорты в views.py на данном этапе.
# Позже, когда дойдем до шага выделения hr, мы перенесем их в hr/forms.py.

class PositionForm(forms.ModelForm):
    class Meta:
        model = Position
        fields = ['name', 'description', 'instruction_file']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Например: Декларант'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 3}),
            'instruction_file': forms.FileInput(attrs={'class': 'form-input'}),
        }

class EmployeePositionForm(forms.ModelForm):
    user = UserChoiceField(
        queryset=User.objects.filter(is_active=True),
        label="Сотрудник",
        widget=forms.Select(attrs={'class': 'form-input'})
    )
    
    class Meta:
        model = EmployeePosition
        fields = ['user', 'position', 'hired_date']
        widgets = {
            'position': forms.Select(attrs={'class': 'form-input'}),
            'hired_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['user'].empty_label = "— Выберите сотрудника —"
        self.fields['position'].empty_label = "— Выберите должность —"

# ВНИМАНИЕ: UserProfileForm и GlobalSettingsForm перенесены в core/forms.py.
# Если views.py выдает ошибку на них, мы добавим их импорт позже, 
# либо вы можете импортировать их прямо в views.py из core.forms

class CloseDealForm(forms.ModelForm):
    class Meta:
        model = Deal
        fields = ['closing_status', 'closing_reason']
        widgets = {
            'closing_status': forms.Select(attrs={'class': 'form-input'}),
            'closing_reason': forms.Textarea(attrs={'class': 'form-input', 'rows': 3, 'placeholder': 'Укажите причину (например: клиент выбрал другого брокера, дорого, передумал)'}),
        }