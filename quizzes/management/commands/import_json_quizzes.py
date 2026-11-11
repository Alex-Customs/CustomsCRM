import json
import os
from django.core.management.base import BaseCommand
from django.conf import settings
from quizzes.models import QuestionBlock

class Command(BaseCommand):
    help = 'Импорт вопросов из JSON в БД'

    def handle(self, *args, **kwargs):
        # Маппинг: имя файла -> код раздела в модели
        files = {
            'section1.json': ('sec1', 'Раздел 1. Проверка запроса'),
            'section2.json': ('sec2', 'Раздел 2. Подготовка ДТ'),
            'section3.json': ('sec3', 'Раздел 3. Проверка ДТ'),
        }

        for filename, (section_code, title) in files.items():
            # Формируем полный путь к файлу в корне проекта
            filepath = os.path.join(settings.BASE_DIR, filename)
            
            if not os.path.exists(filepath):
                self.stdout.write(self.style.ERROR(f'❌ Файл не найден: {filepath}'))
                continue

            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Создаем или обновляем блок
            block, created = QuestionBlock.objects.update_or_create(
                section=section_code,
                defaults={
                    'title': title,
                    'json_data': data,  # Сохраняем весь список вопросов
                    'order': 0,
                }
            )
            
            action = "Создан" if created else "Обновлен"
            self.stdout.write(self.style.SUCCESS(f'✅ {action} блок «{section_code}» ({len(data)} вопросов)'))