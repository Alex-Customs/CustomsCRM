from django import forms
from .models import UserProfile, GlobalSettings, Child

class UserProfileForm(forms.ModelForm):
    first_name = forms.CharField(label="Имя", max_length=150, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Иван'}))
    last_name = forms.CharField(label="Фамилия", max_length=150, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Иванов'}))

    class Meta:
        model = UserProfile
        fields = [
            'avatar', 'phone', 'birth_date',
            'education_institution', 'education_faculty', 'education_year',
            'personnel_number', 'hire_date',
            'theme', 'accent_color', 'bg_image', 'bg_opacity', 'bg_size',
            'sidebar_deco_image', 'sidebar_deco_size', 'sidebar_deco_opacity',
        ]
        widgets = {
            'avatar': forms.FileInput(attrs={'class': 'form-input'}),
            'bg_image': forms.FileInput(attrs={'class': 'form-input'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '+7 900 000-00-00'}),
            'birth_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'education_institution': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'МГУ им. Ломоносова'}),
            'education_faculty': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Экономический'}),
            'education_year': forms.NumberInput(attrs={'class': 'form-input', 'placeholder': '2015'}),
            'personnel_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '001'}),
            'hire_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
            'theme': forms.Select(attrs={'class': 'form-input'}),
            'accent_color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'bg_opacity': forms.NumberInput(attrs={'class': 'form-input', 'type': 'range', 'min': '0', 'max': '1', 'step': '0.05'}),
            'bg_size': forms.NumberInput(attrs={'class': 'form-input', 'type': 'range', 'min': 0, 'max': 2000, 'step': 50}),
            'declaration_layout_preset': forms.Select(attrs={'class': 'form-input'}),
            'sidebar_deco_image': forms.FileInput(attrs={'class': 'form-input', 'accept': 'image/png,image/webp'}),
            'sidebar_deco_size': forms.NumberInput(attrs={'class': 'form-input', 'min': 50, 'max': 1000}),
            'sidebar_deco_opacity': forms.NumberInput(attrs={
                'class': 'form-input', 'type': 'range', 'min': 0, 'max': 1, 'step': 0.05
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Переводим выпадающие списки на русский
        if 'theme' in self.fields:
            self.fields['theme'].empty_label = "— Выберите тему —"
        if 'declaration_layout_preset' in self.fields:
            self.fields['declaration_layout_preset'].empty_label = "— Выберите раскладку —"

        if self.instance and self.instance.user:
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['last_name'].initial = self.instance.user.last_name

    def clean_bg_opacity(self):
        value = self.cleaned_data.get('bg_opacity')
        if value is None:
            return 0.2
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise forms.ValidationError("Прозрачность должна быть числом.")
        if not (0 <= value <= 1):
            raise forms.ValidationError("Прозрачность должна быть от 0 до 1.")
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


class GlobalSettingsForm(forms.ModelForm):
    # Множественный выбор чекбоксами
    modules_enabled = forms.MultipleChoiceField(
        choices=GlobalSettings.MODULE_CHOICES,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'module-checkbox'}),
        required=False,
        label="Включённые модули",
        help_text="Снимите галочку, чтобы скрыть модуль из интерфейса."
    )


    class Meta:
        model = GlobalSettings
        fields = ['kts_limit', 'declaration_layout_preset', 'modules_enabled']
        widgets = {
            'kts_limit': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01'}),
            'declaration_layout_preset': forms.Select(attrs={'class': 'form-input'}),
            'bg_opacity': forms.NumberInput(attrs={'class': 'form-input', 'type': 'range', 'min': 0, 'max': 1, 'step': 0.05}),
            'bg_size': forms.NumberInput(attrs={'class': 'form-input', 'type': 'range', 'min': 0, 'max': 2000, 'step': 50}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            # Преобразуем список из JSON в список чекбоксов
            self.fields['modules_enabled'].initial = self.instance.modules_enabled or []

    def clean_modules_enabled(self):
        # Возвращаем список (JSON сериализует его в массив)
        return self.cleaned_data.get('modules_enabled', [])


class ChildForm(forms.ModelForm):
    class Meta:
        model = Child
        fields = ['name', 'birth_date']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Имя ребенка'}),
            'birth_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}, format='%Y-%m-%d'),
        }