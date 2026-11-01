from django import forms
from .models import (
    Task, Document, Deal, Company, ContactPerson, UserProfile, Salary, PipelineStage, 
    BrokerContract, Broker, BrokerInvoice, ClosingDocument,
    Position, EmployeePosition, Penalty, Child, GlobalSettings, DeclarationFieldSettings,
    Declaration, DeclarationItem, DeclarationDocument, WORK_TYPES
)
from django.contrib.auth.models import User

class UserChoiceField(forms.ModelChoiceField):
    """Поле выбора пользователя, которое показывает ФИО вместо логина."""
    def label_from_instance(self, obj):
        # Если у пользователя есть ФИО — показываем его, иначе логин
        return obj.get_full_name() or obj.username

class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ['description', 'due_date']
        widgets = {
            'description': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Что нужно сделать?'}),
            'due_date': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}),
        }

class DocumentForm(forms.ModelForm):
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
        fields = ['title', 'company', 'work_type', 'amount', 'responsible']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Например: Импорт оборудования'}),
            'company': forms.Select(attrs={'class': 'form-input'}),
            'work_type': forms.Select(attrs={'class': 'form-input'}),
            'amount': forms.NumberInput(attrs={'class': 'form-input', 'placeholder': '0.00', 'step': '0.01'}),
            'responsible': forms.Select(attrs={'class': 'form-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Переопределяем choices, чтобы убрать "- Select an option -"
        self.fields['work_type'].choices = [('', '— Выберите тип работы —')] + list(WORK_TYPES)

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
        fields = ['title', 'company', 'work_type', 'amount', 'responsible', 'stage_ref', 'dt_number']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input'}),
            'company': forms.Select(attrs={'class': 'form-input'}),
            'work_type': forms.Select(attrs={'class': 'form-input'}),
            'amount': forms.TextInput(attrs={'class': 'form-input', 'inputmode': 'decimal'}),
            'responsible': forms.Select(attrs={'class': 'form-input'}),
            'stage_ref': forms.Select(attrs={'class': 'form-input'}),
            'dt_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '10702000/250125/0001234'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Переопределяем choices для типа работы
        self.fields['work_type'].choices = [('', '— Выберите тип работы —')] + list(WORK_TYPES)
        # Настройки этапа воронки
        self.fields['stage_ref'].queryset = PipelineStage.objects.filter(is_active=True).order_by('order')
        self.fields['stage_ref'].empty_label = "— Выберите этап —"
        self.fields['stage_ref'].required = False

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
        }

    def clean_inn(self):
        inn = (self.cleaned_data.get('inn') or '').strip()
        if inn and not (len(inn) in (10, 12) and inn.isdigit()): raise forms.ValidationError("ИНН должен содержать 10 или 12 цифр.")
        return inn
    def clean_kpp(self):
        kpp = (self.cleaned_data.get('kpp') or '').strip()
        if kpp and not (len(kpp) == 9 and kpp.isdigit()): raise forms.ValidationError("КПП должен содержать 9 цифр.")
        return kpp
    def clean_ogrn(self):
        ogrn = (self.cleaned_data.get('ogrn') or '').strip()
        if ogrn and not (len(ogrn) in (13, 15) and ogrn.isdigit()): raise forms.ValidationError("ОГРН должен содержать 13 или 15 цифр.")
        return ogrn

class UserProfileForm(forms.ModelForm):
    first_name = forms.CharField(label="Имя", max_length=150, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Иван'}))
    last_name = forms.CharField(label="Фамилия", max_length=150, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Иванов'}))

    class Meta:
        model = UserProfile
        fields = [
            'avatar', 'phone', 'birth_date', 
            'education_institution', 'education_faculty', 'education_year',
            'personnel_number', 'hire_date',
            'theme', 'accent_color', 'bg_image', 'bg_opacity',
            'declaration_layout_preset',
            'sidebar_deco_image', 'sidebar_deco_size', 'sidebar_deco_opacity',
        ]
        widgets = {
            'avatar': forms.FileInput(attrs={'class': 'form-input'}),
            'bg_image': forms.FileInput(attrs={'class': 'form-input'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '+7 900 000-00-00'}),
            'birth_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'education_institution': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'МГУ им. Ломоносова'}),
            'education_faculty': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Экономический'}),
            'education_year': forms.NumberInput(attrs={'class': 'form-input', 'placeholder': '2015'}),
            'personnel_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '001'}),
            'hire_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'theme': forms.Select(attrs={'class': 'form-input'}),
            'accent_color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'bg_opacity': forms.NumberInput(attrs={'class': 'form-input', 'type': 'range', 'min': '0', 'max': '1', 'step': '0.05'}),
            'declaration_layout_preset': forms.Select(attrs={'class': 'form-input'}),
            'sidebar_deco_image': forms.FileInput(attrs={'class': 'form-input', 'accept': 'image/png,image/webp'}),
            'sidebar_deco_size': forms.NumberInput(attrs={'class': 'form-input', 'min': 50, 'max': 1000}),
            'sidebar_deco_opacity': forms.NumberInput(attrs={
                'class': 'form-input', 'type': 'range', 'min': 0, 'max': 1, 'step': 0.05
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.user:
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['last_name'].initial = self.instance.user.last_name

    def clean_bg_opacity(self):
        value = self.cleaned_data.get('bg_opacity')
        if value is None: return 0.2
        try: value = float(value)
        except (TypeError, ValueError): raise forms.ValidationError("Прозрачность должна быть числом.")
        if not (0 <= value <= 1): raise forms.ValidationError("Прозрачность должна быть от 0 до 1.")
        return value

    def save(self, commit=True):
        profile = super().save(commit=False)
        if commit:
            user = profile.user
            user.first_name = self.cleaned_data['first_name']
            user.last_name = self.cleaned_data['last_name']
            user.save()
            profile.save()
        return profile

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

class BrokerContractForm(forms.ModelForm):
    class Meta:
        model = BrokerContract
        fields = ['broker', 'contract_number', 'contract_date', 'deal', 'comment', 'file']
        widgets = {
            'broker': forms.Select(attrs={'class': 'form-input'}),
            'contract_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '15/2026'}),
            'contract_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'deal': forms.Select(attrs={'class': 'form-input'}),
            'comment': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
        }

class BrokerInvoiceForm(forms.ModelForm):
    class Meta:
        model = BrokerInvoice
        fields = ['broker', 'deal', 'invoice_number', 'invoice_date', 'amount', 'file', 'is_paid', 'comment']
        widgets = {
            'broker': forms.Select(attrs={'class': 'form-input'}),
            'deal': forms.Select(attrs={'class': 'form-input'}),
            'invoice_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '123'}),
            'invoice_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
            'is_paid': forms.CheckboxInput(attrs={'style': 'width: 20px; height: 20px;'}),
            'comment': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }

class ClosingDocumentForm(forms.ModelForm):
    class Meta:
        model = ClosingDocument
        fields = ['company', 'deal', 'doc_type', 'doc_number', 'doc_date', 'amount', 'file', 'comment']
        widgets = {
            'company': forms.Select(attrs={'class': 'form-input'}),
            'deal': forms.Select(attrs={'class': 'form-input'}),
            'doc_type': forms.Select(attrs={'class': 'form-input'}),
            'doc_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'А-123'}),
            'doc_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
            'comment': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }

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
    class Meta:
        model = EmployeePosition
        fields = ['user', 'position', 'hired_date']
        widgets = {
            'user': forms.Select(attrs={'class': 'form-input'}),
            'position': forms.Select(attrs={'class': 'form-input'}),
            'hired_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
        }

class PenaltyForm(forms.ModelForm):
    class Meta:
        model = Penalty
        fields = ['user', 'deal', 'amount', 'reason', 'date']
        widgets = {
            'user': forms.Select(attrs={'class': 'form-input'}),
            'deal': forms.Select(attrs={'class': 'form-input'}),
            'amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'reason': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
            'date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
        }

class ChildForm(forms.ModelForm):
    class Meta:
        model = Child
        fields = ['name', 'birth_date']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Имя ребенка'}),
            'birth_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
        }

class DeclarationFieldSettingsForm(forms.ModelForm):
    class Meta:
        model = DeclarationFieldSettings
        fields = ['field_code', 'is_visible', 'width_span', 'order']
        widgets = {
            'field_code': forms.TextInput(attrs={'class': 'form-input', 'readonly': 'readonly'}),
            'is_visible': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'width_span': forms.Select(choices=[(i, i) for i in range(1, 7)], attrs={'class': 'form-input'}),
            'order': forms.NumberInput(attrs={'class': 'form-input'}),
        }

class GlobalSettingsForm(forms.ModelForm):
    class Meta:
        model = GlobalSettings
        fields = ['kts_limit', 'declaration_layout_preset']
        widgets = {
            'kts_limit': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'declaration_layout_preset': forms.Select(attrs={'class': 'form-input'}),
        }

class DeclarationForm(forms.ModelForm):
    declarant = UserChoiceField(
        queryset=User.objects.filter(is_active=True),
        label="Декларант",
        required=False,
        widget=forms.Select(attrs={'class': 'form-input company-select'})
    )
    
    class Meta:
        model = Declaration
        fields = [
            'declaration_type', 'sender', 'receiver',
            'forms_count', 'departure_spec', 'total_goods', 'total_places', 'reference_number',
            'fin_responsible', 'trade_country', 'total_customs_value',
            'declarant_company', 'declarant_info',
            'country_departure', 'country_origin', 'country_destination',
            'transport_at_departure', 'transport_at_border', 'containers',
            'delivery_terms', 'invoice_currency', 'invoice_amount', 'currency_rate',
            'deal_character', 'transport_mode_border', 'transport_mode_inside',
            'customs_office', 'goods_location', 'place_and_date',
            'service_notes', 'completion_info',
        ]
        widgets = {
            'declaration_type': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'ЭК 10 ЭД'}),
            'sender': forms.Select(attrs={'class': 'form-input company-select'}),
            'receiver': forms.Select(attrs={'class': 'form-input company-select'}),
            'forms_count': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '1'}),
            'departure_spec': forms.TextInput(attrs={'class': 'form-input'}),
            'total_goods': forms.NumberInput(attrs={'class': 'form-input', 'min': 0}),
            'total_places': forms.NumberInput(attrs={'class': 'form-input', 'min': 0}),
            'reference_number': forms.TextInput(attrs={'class': 'form-input'}),
            'fin_responsible': forms.Select(attrs={'class': 'form-input company-select'}),
            'trade_country': forms.TextInput(attrs={'class': 'form-input'}),
            'total_customs_value': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'declarant_company': forms.Select(attrs={'class': 'form-input company-select'}),
            'declarant_info': forms.TextInput(attrs={'class': 'form-input'}),
            'country_departure': forms.TextInput(attrs={'class': 'form-input'}),
            'country_origin': forms.TextInput(attrs={'class': 'form-input'}),
            'country_destination': forms.TextInput(attrs={'class': 'form-input'}),
            'transport_at_departure': forms.TextInput(attrs={'class': 'form-input'}),
            'transport_at_border': forms.TextInput(attrs={'class': 'form-input'}),
            'containers': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
            'delivery_terms': forms.TextInput(attrs={'class': 'form-input'}),
            'invoice_currency': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'USD'}),
            'invoice_amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'currency_rate': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.0001'}),
            'deal_character': forms.TextInput(attrs={'class': 'form-input'}),
            'transport_mode_border': forms.TextInput(attrs={'class': 'form-input'}),
            'transport_mode_inside': forms.TextInput(attrs={'class': 'form-input'}),
            'customs_office': forms.TextInput(attrs={'class': 'form-input'}),
            'goods_location': forms.TextInput(attrs={'class': 'form-input'}),
            'place_and_date': forms.TextInput(attrs={'class': 'form-input'}),
            'service_notes': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
            'completion_info': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        company_qs = Company.objects.all().order_by('name')
        for field_name in ['sender', 'receiver', 'fin_responsible', 'declarant_company']:
            self.fields[field_name].queryset = company_qs
            self.fields[field_name].empty_label = "— Не выбрано —"
        self.fields['sender'].empty_label = "— Выберите отправителя —"
        self.fields['receiver'].empty_label = "— Выберите получателя —"
        self.fields['fin_responsible'].empty_label = "— Выберите лицо —"
        self.fields['declarant_company'].empty_label = "— Выберите декларанта —"


class DeclarationItemForm(forms.ModelForm):
    class Meta:
        model = DeclarationItem
        fields = [
            'item_number', 'description', 'tnved_code', 'country_origin',
            'gross_weight', 'preferences', 'procedure', 'net_weight',
            'quota', 'prev_document', 'additional_unit',
            'price', 'mos_code', 'customs_value', 'stat_value',
            'quantity', 'unit',
        ]
        widgets = {
            'item_number': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 4}),
            'tnved_code': forms.TextInput(attrs={'class': 'form-input'}),
            'country_origin': forms.TextInput(attrs={'class': 'form-input'}),
            'gross_weight': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.001'}),
            'preferences': forms.TextInput(attrs={'class': 'form-input'}),
            'procedure': forms.TextInput(attrs={'class': 'form-input'}),
            'net_weight': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.001'}),
            'quota': forms.TextInput(attrs={'class': 'form-input'}),
            'prev_document': forms.TextInput(attrs={'class': 'form-input'}),
            'additional_unit': forms.TextInput(attrs={'class': 'form-input'}),
            'price': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'mos_code': forms.TextInput(attrs={'class': 'form-input'}),
            'customs_value': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'stat_value': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.001'}),
            'unit': forms.TextInput(attrs={'class': 'form-input'}),
        }


class DeclarationDocumentForm(forms.ModelForm):
    class Meta:
        model = DeclarationDocument
        fields = ['doc_code', 'name', 'number', 'date', 'related_item', 'file']
        widgets = {
            'doc_code': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '01011'}),
            'name': forms.TextInput(attrs={'class': 'form-input'}),
            'number': forms.TextInput(attrs={'class': 'form-input'}),
            'date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'related_item': forms.Select(attrs={'class': 'form-input'}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
        }