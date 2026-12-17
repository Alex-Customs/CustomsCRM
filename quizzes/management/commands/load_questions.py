import json
import os
from django.core.management.base import BaseCommand
from quizzes.models import QuestionBlock

class Command(BaseCommand):
    help = 'Загружает вопросы из JSON файлов в базу данных'

    def handle(self, *args, **options):
        json_dir = os.path.join('data', 'questions') 
        
        if not os.path.exists(json_dir):
            self.stdout.write(self.style.ERROR(f'Папка {json_dir} не найдена.'))
            return

        for filename in os.listdir(json_dir):
            if filename.endswith('.json'):
                filepath = os.path.join(json_dir, filename)
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    
                    section_map = {
                        'section1.json': 'sec1',
                        'section2.json': 'sec2',
                        'section3.json': 'sec3',
                        'section4.json': 'sec4',
                    }
                    section = section_map.get(filename)
                    if not section:
                        continue
                    
                    # Проверяем: если это список, берем первый элемент (или весь список, если нужно)
                    if isinstance(data, list):
                        # Если это список вопросов, сохраняем его целиком в json_data
                        title = f"Раздел {section} (загружено из {filename})"
                        json_data = data
                    elif isinstance(data, dict):
                        title = data.get('title', filename)
                        json_data = data
                    else:
                        self.stdout.write(self.style.ERROR(f'Неизвестный формат в {filename}'))
                        continue
                    
                    QuestionBlock.objects.update_or_create(
                        section=section,
                        title=title,
                        defaults={
                            'json_data': json_data
                        }
                    )
                    self.stdout.write(self.style.SUCCESS(f'Загружен {filename}'))