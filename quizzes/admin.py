from django.contrib import admin
from django.utils.html import format_html
from .models import QuestionBlock, AnswerOption, QuizQuestion, QuizOption, QuizResult


class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    fk_name = 'question'
    extra = 1


@admin.register(QuestionBlock)
class QuestionBlockAdmin(admin.ModelAdmin):
    list_display = ('title', 'section', 'order')
    list_filter = ('section',)
    inlines = [AnswerOptionInline]


class QuizOptionInline(admin.TabularInline):
    model = QuizOption
    extra = 1


@admin.register(QuizQuestion)
class QuizQuestionAdmin(admin.ModelAdmin):
    list_display = ('title', 'image_preview')
    inlines = [QuizOptionInline]

    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="height: 50px;" />', obj.image.url)
        return "—"
    image_preview.short_description = "Картинка"


@admin.register(QuizResult)
class QuizResultAdmin(admin.ModelAdmin):
    list_display = ('user', 'score', 'total_questions', 'percent_display', 'created_at')
    list_filter = ('user',)
    search_fields = ('user__username',)

    def percent_display(self, obj):
        return f"{obj.percent}%"
    percent_display.short_description = "Процент"