from django.db import models
from django.contrib.auth.models import User

class QuizCategory(models.Model):
    """Тематика теста (например: Декларирование, Сертификация, КТС)."""
    name = models.CharField("Название тематики", max_length=255)
    code = models.CharField("Код (внутренний)", max_length=50, blank=True, null=True)
    description = models.TextField("Описание", blank=True, null=True)
    icon = models.CharField(
        "Иконка (эмодзи)", 
        max_length=10, 
        default='📚',
        help_text="Например: 📋, 📄, 🧮, ⚖️"
    )
    color = models.CharField(
        "Цвет (HEX)", 
        max_length=7, 
        default='#4CAF50'
    )
    is_active = models.BooleanField("Активна", default=True)
    order = models.PositiveIntegerField("Порядок", default=0)

    class Meta:
        ordering = ['order', 'name']
        verbose_name = "Тематика теста"
        verbose_name_plural = "Тематики тестов"

    def __str__(self):
        return f"{self.icon} {self.name}"


class QuestionBlock(models.Model):
    SECTION_CHOICES = [
        ('sec1', 'Раздел 1'),
        ('sec2', 'Раздел 2'),
        ('sec3', 'Раздел 3'),
    ]
    section = models.CharField("Раздел", max_length=10, choices=SECTION_CHOICES)
    title = models.TextField("Вопрос")
    order = models.PositiveIntegerField("Порядок", default=0)
    description = models.TextField("Описание", blank=True, null=True)
    json_data = models.JSONField("JSON данные", default=dict, blank=True)

    class Meta:
        verbose_name = "Вопрос чек-листа"
        verbose_name_plural = "Вопросы чек-листа"
        ordering = ['section', 'order']

    def __str__(self):
        return f"[{self.get_section_display()}] {self.title[:50]}"


class AnswerOption(models.Model):
    ACTION_CHOICES = [
        ('next', 'Далее'),
        ('stop', 'Стоп'),
        ('to_main', 'На главную'),
    ]
    question = models.ForeignKey(QuestionBlock, on_delete=models.CASCADE, related_name='answer_options', verbose_name="Вопрос")
    text = models.CharField("Ответ", max_length=255)
    action = models.CharField("Действие", max_length=20, choices=ACTION_CHOICES, default='next')
    next_question = models.ForeignKey(QuestionBlock, on_delete=models.SET_NULL, null=True, blank=True, related_name='+', verbose_name="Следующий вопрос")

    class Meta:
        verbose_name = "Вариант ответа"
        verbose_name_plural = "Варианты ответов"

    def __str__(self):
        return f"{self.question.title[:30]} → {self.text}"


class QuizQuestion(models.Model):
    title = models.TextField("Вопрос")
    image = models.ImageField("Картинка", upload_to='quiz/', blank=True, null=True)
    explanation = models.TextField("Пояснение", blank=True, null=True)

    # НОВОЕ: привязка к тематике
    category = models.ForeignKey(
        QuizCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='questions',
        verbose_name="Тематика"
    )

    class Meta:
        verbose_name = "Вопрос теста"
        verbose_name_plural = "Вопросы теста"

    def __str__(self):
        return self.title[:50]


class QuizOption(models.Model):
    question = models.ForeignKey(QuizQuestion, on_delete=models.CASCADE, related_name='options', verbose_name="Вопрос")
    text = models.CharField("Вариант ответа", max_length=500)
    is_correct = models.BooleanField("Правильный", default=False)

    class Meta:
        verbose_name = "Вариант теста"
        verbose_name_plural = "Варианты теста"

    def __str__(self):
        return f"{self.text[:30]}"


class QuizResult(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='quiz_results', verbose_name="Сотрудник")
    category = models.ForeignKey(  # <-- НОВОЕ
        QuizCategory, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='results',
        verbose_name="Тематика"
    )
    score = models.PositiveIntegerField("Правильных", default=0)
    total_questions = models.PositiveIntegerField("Всего вопросов", default=0)
    details = models.JSONField("Детали", default=dict)
    created_at = models.DateTimeField("Дата", auto_now_add=True)

    class Meta:
        verbose_name = "Результат теста"
        verbose_name_plural = "Результаты тестов"
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} — {self.score}/{self.total_questions}"

    @property
    def percent(self):
        if self.total_questions:
            return int((self.score / self.total_questions) * 100)
        return 0

class ChecklistQuestion(models.Model):
    """Вопрос чек-листа (отдельная запись, правится в админке)."""
    block = models.ForeignKey(
        QuestionBlock, on_delete=models.CASCADE,
        related_name='checklist_questions', verbose_name="Раздел (блок)"
    )
    title = models.CharField("Заголовок", max_length=255, blank=True, null=True)
    description = models.TextField("Пояснение", blank=True, null=True)
    ext_id = models.CharField("ID из JSON", max_length=50, blank=True, null=True)  # 'q1', 'info3' и т.п.
    text = models.TextField("Текст вопроса")
    order = models.PositiveIntegerField("Порядок", default=0)
    image = models.ImageField("Картинка", upload_to='checklist_images/', blank=True, null=True)
    file = models.FileField("Файл", upload_to='checklist_files/', blank=True, null=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = "Вопрос чек-листа (отдельный)"
        verbose_name_plural = "Вопросы чек-листа (отдельные)"


class ChecklistAnswer(models.Model):
    """Вариант ответа к вопросу чек-листа."""
    ACTION_CHOICES = [
        ('next', 'Далее'),
        ('stop', 'Стоп'),
        ('info', 'Инфо'),
    ]
    question = models.ForeignKey(
        ChecklistQuestion, on_delete=models.CASCADE,
        related_name='answers', verbose_name="Вопрос"
    )
    label = models.CharField("Текст ответа", max_length=255)
    type = models.CharField("Тип действия", max_length=20, choices=ACTION_CHOICES, default='next')
    next_question = models.ForeignKey(
        ChecklistQuestion, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='previous_answers', verbose_name="Следующий вопрос (выбор из списка)"
    )
    next_id = models.CharField("Следующий вопрос (ID из JSON)", max_length=50, blank=True, null=True)
    message = models.TextField("Сообщение (для info)", blank=True, null=True)
    order = models.PositiveIntegerField("Порядок", default=0)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = "Вариант ответа (чек-лист)"
        verbose_name_plural = "Варианты ответа (чек-лист)"