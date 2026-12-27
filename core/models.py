from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


WORK_TYPES = (
    ('DT', 'Декларирование'),
    ('SERT', 'Сертификация'),
    ('KTS', 'Таможенная стоимость'),
    ('UR', 'Юридическая работа'),
    ('RAS', 'Расчёт поставки'),
    ('TORG', 'Торговля'),
)


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    avatar = models.ImageField("Аватар", upload_to='avatars/', blank=True, null=True)
    phone = models.CharField("Телефон", max_length=20, blank=True, null=True)

    birth_date = models.DateField("Дата рождения", blank=True, null=True)
    education_institution = models.CharField("Институт / Университет", max_length=255, blank=True, null=True)
    education_faculty = models.CharField("Факультет / Специальность", max_length=255, blank=True, null=True)
    education_year = models.PositiveIntegerField("Год окончания", blank=True, null=True)
    personnel_number = models.CharField("Табельный номер", max_length=50, blank=True, null=True)
    hire_date = models.DateField("Дата приема на работу", blank=True, null=True)

    THEME_CHOICES = (
        ('dark', 'Тёмная'),
        ('light', 'Светлая'),
        ('santorini', 'Санторини'),
        ('bukhara', 'Бухара'),
        ('spring', 'Весенняя'),
        ('dubai', 'Дубаи'),
        ('vladivostok', 'Владивосток'),
        ('forest', 'Лес'),
        ('lavender', 'Поле лаванды'),
        ('mojito', 'Мохито'),
    )
    theme = models.CharField("Тема", max_length=20, choices=THEME_CHOICES, default='dark')
    accent_color = models.CharField("Цвет акцента", max_length=7, default='#4CAF50')
    bg_image = models.ImageField("Фоновый рисунок", upload_to='backgrounds/', blank=True, null=True)
    bg_opacity = models.FloatField("Прозрачность фона", default=0.2)
        # НОВОЕ ПОЛЕ ДЛЯ РАЗМЕРА ФОНА
    bg_size = models.PositiveIntegerField(
        "Размер фонового рисунка (px)", 
        default=0, 
        help_text="0 — на весь экран (cover), иначе — фиксированный размер в пикселях"
    )

    # --- ДЕКОР САЙДБАРА ---
    sidebar_deco_image = models.ImageField(
        "Декор сайдбара (картинка-паттерн)",
        upload_to='sidebar_decor/',
        blank=True, null=True,
        help_text="Загрузите PNG с прозрачностью. Узор будет повторяться по сайдбару."
    )
    sidebar_deco_size = models.PositiveIntegerField(
        "Размер узора (px)", default=200,
        help_text="Чем больше — тем крупнее узор и реже повторяется."
    )
    sidebar_deco_opacity = models.FloatField(
        "Прозрачность декора", default=0.15,
        help_text="0 — невидимо, 1 — полностью видно. Рекомендуется 0.1–0.25."
    )

    DECLARATION_LAYOUT_CHOICES = (
        ('ved', 'Окна (ВЭД-декларант)'),
        ('alta', 'Список (Альта-ГТД)'),
        ('custom', 'Свой (бланк ДТ)'),
    )
    declaration_layout_preset = models.CharField(
        "Раскладка ДТ",
        max_length=20,
        choices=DECLARATION_LAYOUT_CHOICES,
        default='ved'
    )
    declaration_blank_scale = models.PositiveSmallIntegerField(
        "Масштаб бланка ДТ (%)",
        default=0,
        help_text="0 = авто (по ширине окна). Иначе фиксированный масштаб в процентах."
    )

    class Meta:
        verbose_name = "Профиль пользователя"
        verbose_name_plural = "Профили пользователей"

    def __str__(self):
        return f"Профиль {self.user.username}"

    @property
    def full_name(self):
        return self.user.get_full_name() or self.user.username


class Child(models.Model):
    employee = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='children', verbose_name="Сотрудник")
    name = models.CharField("Имя ребенка", max_length=255)
    birth_date = models.DateField("Дата рождения")

    class Meta:
        verbose_name = "Ребенок"
        verbose_name_plural = "Дети"

    def __str__(self):
        return f"{self.name} ({self.employee.user.username})"


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    if hasattr(instance, 'profile'):
        instance.profile.save()


class GlobalSettings(models.Model):
    kts_limit = models.DecimalField(
        "Лимит КТС (₽)", max_digits=12, decimal_places=2, default=10000.00,
        help_text="Если сумма сделки КТС больше этого значения, создается задача"
    )

    declaration_layout_preset = models.CharField(
        "Глобальная раскладка ДТ",
        max_length=20,
        choices=UserProfile.DECLARATION_LAYOUT_CHOICES,
        default='ved'
    )

    # НОВОЕ ПОЛЕ
    MODULE_CHOICES = (
        ('declarations', '📋 Декларации'),
        ('chats', '💬 Внутренний чат'),
        ('references', '📚 Справочник'),
        ('quizzes', '🧪 Тестирование'),
        ('messaging', '✉️ Сообщения внешние'),
        ('calculator', '🧮 Калькулятор'),
        ('hr', '👥 Кадры'),
    )
    
    # Храним список включённых модулей в JSON
    modules_enabled = models.JSONField(
        "Включённые модули",
        default=list,
        blank=True,
        help_text="Список идентификаторов включённых модулей"
    )
    
    class Meta:
        verbose_name = "Глобальные настройки"
        verbose_name_plural = "Глобальные настройки"
    
    def __str__(self):
        return f"Настройки (Лимит КТС: {self.kts_limit} ₽)"
        
    # Хелпер для проверки в шаблонах и views
    def is_module_enabled(self, module_code):
        return module_code in (self.modules_enabled or [])