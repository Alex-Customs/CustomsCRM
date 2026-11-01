from django.core.management.base import BaseCommand
from crm.models import PipelineStage, ReferenceArticle, QuizQuestion, QuizOption, GlobalSettings


class Command(BaseCommand):
    help = 'Заполняет базу базовыми данными: этапы воронки, справочник, тесты'

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("=== Начинаем заполнение базы ==="))

        # 1. Этапы воронки
        stages = [
            ("Новый лид", 1, "#4CAF50"),
            ("Сбор документов", 2, "#2196F3"),
            ("Подготовка ДТ", 3, "#FFC107"),
            ("Проверка ДТ", 4, "#E91E63"),
            ("Выпуск", 5, "#9C27B0"),
            ("Закрыта", 6, "#9E9E9E"),
        ]
        created_stages = 0
        for name, order, color in stages:
            _, created = PipelineStage.objects.get_or_create(
                name=name,
                defaults={'order': order, 'color': color, 'is_active': True}
            )
            if created:
                created_stages += 1
        self.stdout.write(self.style.SUCCESS(f"✅ Этапы воронки: создано {created_stages}, всего {PipelineStage.objects.count()}"))

        # 2. Глобальные настройки
        _, created = GlobalSettings.objects.get_or_create(id=1)
        if created:
            self.stdout.write(self.style.SUCCESS("✅ Глобальные настройки созданы"))
        else:
            self.stdout.write("ℹ️  Глобальные настройки уже есть")

        # 3. Справочник (если пустой)
        if ReferenceArticle.objects.count() == 0:
            article = ReferenceArticle.objects.create(
                title="Добро пожаловать в Справочник",
                content=(
                    "Здесь будут размещаться инструкции, регламенты и полезные статьи.\n\n"
                    "Вы можете добавлять новые статьи через админку:\n"
                    "Админка → Справочник (Статьи)."
                ),
                order=1,
                is_published=True,
            )
            self.stdout.write(self.style.SUCCESS(f"✅ Справочник: создана тестовая статья «{article.title}»"))
        else:
            self.stdout.write(f"ℹ️  Справочник: уже есть {ReferenceArticle.objects.count()} статей")

        # 4. Тесты (если пустые)
        if QuizQuestion.objects.count() == 0:
            q1 = QuizQuestion.objects.create(
                title="Что такое ТН ВЭД?",
                explanation="ТН ВЭД — Товарная номенклатура внешнеэкономической деятельности.",
            )
            QuizOption.objects.create(question=q1, text="Товарная номенклатура внешнеэкономической деятельности", is_correct=True)
            QuizOption.objects.create(question=q1, text="Таможенный налог на ввозимые деньги", is_correct=False)
            QuizOption.objects.create(question=q1, text="Транспортный норматив внешней доставки", is_correct=False)

            q2 = QuizQuestion.objects.create(
                title="Что означает аббревиатура ДТ?",
                explanation="ДТ — декларация на товары.",
            )
            QuizOption.objects.create(question=q2, text="Декларация на товары", is_correct=True)
            QuizOption.objects.create(question=q2, text="Договор таможни", is_correct=False)
            QuizOption.objects.create(question=q2, text="Дополнительный тариф", is_correct=False)

            self.stdout.write(self.style.SUCCESS("✅ Тесты: создано 2 вопроса с вариантами ответов"))
        else:
            self.stdout.write(f"ℹ️  Тесты: уже есть {QuizQuestion.objects.count()} вопросов")

        self.stdout.write(self.style.MIGRATE_HEADING("=== Готово! ==="))
        self.stdout.write("Теперь можно проверить:")
        self.stdout.write("  • /kanban/           — воронка")
        self.stdout.write("  • /reference/        — справочник")
        self.stdout.write("  • /quiz/             — тесты")