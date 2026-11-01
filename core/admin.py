from django.contrib import admin
from .models import UserProfile, GlobalSettings, Child
from hr.models import Salary, CommissionRule


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'theme', 'accent_color')
    list_filter = ('theme',)
    search_fields = ('user__username', 'phone')


@admin.register(GlobalSettings)
class GlobalSettingsAdmin(admin.ModelAdmin):
    pass


@admin.register(Child)
class ChildAdmin(admin.ModelAdmin):
    list_display = ('name', 'employee', 'birth_date')
    search_fields = ('name', 'employee__user__username')