from django.contrib import admin
from django.utils.html import format_html
from .models import (
    QuestionBlock, AnswerOption, 
    QuizCategory, QuizQuestion, QuizOption, QuizResult,
)


class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    fk_name = 'question'
    extra = 1


@admin.register(QuestionBlock)
class QuestionBlockAdmin(admin.ModelAdmin):
    list_display = ('title', 'section', 'order')
    list_filter = ('section',)
    inlines = [AnswerOptionInline]


# ============================================================
#  ТЕМАТИКИ ТЕСТОВ
# ============================================================
@admin.register(QuizCategory)
class QuizCategoryAdmin(admin.ModelAdmin):
    list_display = ('icon', 'name', 'code', 'is_active', 'order')
    list_editable = ('is_active', 'order')
    list_filter = ('is_active',)
    search_fields = ('name', 'code', 'description')


# ============================================================
#  ВОПРОСЫ ТЕСТОВ
# ============================================================
class QuizOptionInline(admin.TabularInline):
    model = QuizOption
    extra = 1


@admin.register(QuizQuestion)
class QuizQuestionAdmin(admin.ModelAdmin):
    list_display = ('title_short', 'category', 'image_preview')
    list_filter = ('category',)             # <-- фильтр по тематике
    search_fields = ('title', 'explanation')
    inlines = [QuizOptionInline]

    def title_short(self, obj):
        return obj.title[:60] + ('...' if len(obj.title) > 60 else '')
    title_short.short_description = 'Вопрос'

    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="height: 50px;" />', obj.image.url)
        return "—"
    image_preview.short_description = "Картинка"


# ============================================================
#  РЕЗУЛЬТАТЫ ТЕСТОВ
# ============================================================
@admin.register(QuizResult)
class QuizResultAdmin(admin.ModelAdmin):
    list_display = ('user', 'category', 'score', 'total_questions', 'percent_display', 'created_at')
    list_filter = ('category', 'user', 'created_at')   # <-- добавлен фильтр по тематике
    search_fields = ('user__first_name', 'user__last_name', 'user__username')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at',)

    def percent_display(self, obj):
        return f"{obj.percent}%"
    percent_display.short_description = "Процент"