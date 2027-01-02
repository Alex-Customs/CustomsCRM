from django import forms
from .models import Declaration, DeclarationItem, DeclarationDocument, DeclarationFieldSettings

class DeclarationForm(forms.ModelForm):
    class Meta:
        model = Declaration
        exclude = [
            'deal', 'declarant', 'access_users', 'created_at', 'updated_at',
            'parent', 'version', 'document_kind', 'source_document_id',
            'ref_document_id', 'source_file', 'gtd_number', 'gtd_date', 'customs_code',
        ]

        widgets = {
            'declaration_type': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'ИМ 40 ЭД'}),
            'index': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '10702000/250125/0001234'}),
            'invoice_currency': forms.TextInput(attrs={'class': 'form-input', 'maxlength': '3', 'placeholder': 'USD'}),
            'invoice_amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'currency_rate': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.0001'}),
            'total_customs_value': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'trade_country': forms.TextInput(attrs={'class': 'form-input', 'maxlength': '2'}),
            'country_departure': forms.TextInput(attrs={'class': 'form-input'}),
            'country_origin': forms.TextInput(attrs={'class': 'form-input'}),
            'country_destination': forms.TextInput(attrs={'class': 'form-input'}),
            'transport_at_departure': forms.TextInput(attrs={'class': 'form-input'}),
            'transport_at_border': forms.TextInput(attrs={'class': 'form-input'}),
            'containers': forms.TextInput(attrs={'class': 'form-input'}),
            'delivery_terms': forms.TextInput(attrs={'class': 'form-input'}),
            'customs_office': forms.TextInput(attrs={'class': 'form-input'}),
            'goods_location': forms.TextInput(attrs={'class': 'form-input'}),
            'declarant_info': forms.TextInput(attrs={'class': 'form-input'}),
            'place_and_date': forms.TextInput(attrs={'class': 'form-input'}),
        }


class DeclarationItemForm(forms.ModelForm):
    class Meta:
        model = DeclarationItem
        exclude = ['declaration']
        widgets = {
            'item_number': forms.NumberInput(attrs={'class': 'form-input'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
            'tnved_code': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '8413 70 810 0'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.001'}),
            'unit': forms.TextInput(attrs={'class': 'form-input'}),
            'gross_weight': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.001'}),
            'net_weight': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.001'}),
            'price': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'customs_value': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'country_origin': forms.TextInput(attrs={'class': 'form-input', 'maxlength': '2'}),
            'mos_code': forms.TextInput(attrs={'class': 'form-input', 'maxlength': '1'}),
        }


class DeclarationDocumentForm(forms.ModelForm):
    class Meta:
        model = DeclarationDocument
        exclude = ['declaration']
        widgets = {
            'doc_code': forms.TextInput(attrs={'class': 'form-input'}),
            'name': forms.TextInput(attrs={'class': 'form-input'}),
            'number': forms.TextInput(attrs={'class': 'form-input'}),
            'date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
        }


class DeclarationImportForm(forms.Form):
    """Загрузка выпущенного XML/ZIP-пакета ФТС."""
    file = forms.FileField(
        label="Файл пакета",
        help_text="XML или ZIP. Внутри ZIP могут быть ДТ, ДТС, КТС, маркер выпуска.",
        widget=forms.FileInput(attrs={'class': 'form-input', 'accept': '.xml,.zip'})
    )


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
