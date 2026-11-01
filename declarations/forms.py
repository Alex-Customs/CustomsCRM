from django import forms
from .models import Declaration, DeclarationItem, DeclarationDocument, DeclarationFieldSettings

class DeclarationForm(forms.ModelForm):
    class Meta:
        model = Declaration
        # Исключаем поля, которые заполняются автоматически (deal, declarant, access_users)
        exclude = ['deal', 'declarant', 'access_users', 'created_at', 'updated_at']
        
        widgets = {
            'declaration_type': forms.TextInput(attrs={'class': 'form-input'}),
            'index': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '10702000/250125/0001234'}),
            # Сюда нужно будет добавить виджеты для остальных полей ДТ, 
            # когда вы будете их настраивать. Пока Django сгенерирует их автоматически.
        }


class DeclarationItemForm(forms.ModelForm):
    class Meta:
        model = DeclarationItem
        exclude = ['declaration']
        widgets = {
            'item_number': forms.NumberInput(attrs={'class': 'form-input'}),
            'product_name': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
            'tnved_code': forms.TextInput(attrs={'class': 'form-input'}),
            'gross_weight': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.001'}),
            'net_weight': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.001'}),
            'customs_value': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
        }


class DeclarationDocumentForm(forms.ModelForm):
    class Meta:
        model = DeclarationDocument
        exclude = ['declaration']
        widgets = {
            'doc_code': forms.TextInput(attrs={'class': 'form-input'}),
            'doc_name': forms.TextInput(attrs={'class': 'form-input'}),
            'doc_number': forms.TextInput(attrs={'class': 'form-input'}),
            'doc_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
        }


class DeclarationFieldSettingsForm(forms.ModelForm):
    class Meta:
        model = DeclarationFieldSettings
        fields = ['field_code', 'is_visible', 'width_span', 'order']
        widgets = {
            'field_code': forms.TextInput(attrs={'class': 'form-input'}),
            'is_visible': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'width_span': forms.NumberInput(attrs={'class': 'form-input', 'min': 1, 'max': 12}),
            'order': forms.NumberInput(attrs={'class': 'form-input'}),
        }