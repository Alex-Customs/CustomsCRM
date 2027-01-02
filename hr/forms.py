from django import forms
from .models import Salary, Position, EmployeePosition, Penalty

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
            'hired_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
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
            'date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
        }