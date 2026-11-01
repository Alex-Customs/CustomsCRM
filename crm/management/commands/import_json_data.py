import json
import os
from pathlib import Path
from django.core.management.base import BaseCommand
from django.conf import settings
from crm.models import (
    QuestionBlock, AnswerOption, QuizQuestion, QuizOption, ReferenceArticle
)

class Command(BaseCommand):
    help = 'Импорт данных из JSON файлов в базу данных'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Начинаем импорт...'))

        # Путь к папке data (в корне проекта)
        data_dir = Path(settings.BASE_DIR) / 'data'
        
        if not data_dir.exists():
            self.stdout.write(self.style.ERROR('Папка data не найдена!'))
            return

        # --- 1. ИМПОРТ ЧЕК-ЛИСТОВ (Разделы 1, 2, 3) ---
        self.import_checklist(data_dir, 'section1.json', 'sec1', 'Раздел 1')
        self.import_checklist(data_dir, 'section2.json', 'sec2', 'Раздел 2')
        self.import_checklist(data_dir, 'section3.json', 'sec3', 'Раздел 3')

        # --- 2. ИМПОРТ ТЕСТОВ (Раздел 6) ---
        self.import_quiz(data_dir, 'section6_test.json')

        # --- 3. ИМПОРТ СПРАВОЧНИКА ---
        self.import_reference(data_dir, 'reference.json')

        self.stdout.write(self.style.SUCCESS('Импорт завершен успешно!'))

    def import_checklist(self, data_dir, filename, section_code, section_name):
        filepath = data_dir / filename
        if not filepath.exists():
            self.stdout.write(self.style.WARNING(f'Файл {filename} не найден, пропускаем.'))
            return

        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        self.stdout.write(f'Импорт {section_name} ({len(data)} вопросов)...')

        # Сначала удалим старые вопросы для этого раздела, чтобы избежать дублей
        QuestionBlock.objects.filter(section=section_code).delete()

        # Первый проход: создаем вопросы без связей
        question_map = {}
        for idx, item in enumerate(data):
            q = QuestionBlock.objects.create(
                section=section_code,
                title=item.get('title', 'Без названия'),
                description=item.get('text', ''),
                order=idx
            )
            question_map[item.get('id')] = q

        # Второй проход: создаем ответы
        for idx, item in enumerate(data):
            q = question_map[item.get('id')]
            answers = item.get('answers', [])
            
            for a_idx, ans in enumerate(answers):
                next_action = ans.get('next', 'next')
                
                # Логика парсинга next
                action = 'next'
                next_q = None
                
                if next_action == 'stop': action = 'stop'
                elif next_action == 'retry': action = 'retry'
                elif next_action == 'to_main': action = 'to_main'
                elif next_action == 'goto_ref': action = 'to_main' # Упрощаем
                elif next_action in question_map:
                    next_q = question_map[next_action]
                
                AnswerOption.objects.create(
                    question=q,
                    label=ans.get('label', 'Далее'),
                    answer_type=ans.get('type', 'default'),
                    action=action,
                    stop_message=ans.get('message', ''),
                    next_question=next_q,
                    order=a_idx
                )

    def import_quiz(self, data_dir, filename):
        filepath = data_dir / filename
        if not filepath.exists():
            self.stdout.write(self.style.WARNING(f'Файл {filename} не найден, пропускаем.'))
            return

        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        self.stdout.write(f'Импорт Тестирования ({len(data)} вопросов)...')

        QuizQuestion.objects.all().delete()

        for item in data:
            q = QuizQuestion.objects.create(
                title=item.get('title', 'Вопрос'),
                explanation=item.get('text', '')
            )
            for ans in item.get('answers', []):
                QuizOption.objects.create(
                    question=q,
                    text=ans.get('label', ''),
                    is_correct=ans.get('is_correct', False)
                )

    def import_reference(self, data_dir, filename):
        filepath = data_dir / filename
        if not filepath.exists():
            self.stdout.write(self.style.WARNING(f'Файл {filename} не найден, пропускаем.'))
            return

        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        self.stdout.write(f'Импорт Справочника ({len(data)} статей)...')

        ReferenceArticle.objects.all().delete()

        for idx, item in enumerate(data):
            ReferenceArticle.objects.create(
                title=item.get('title', 'Статья'),
                content=item.get('content', ''),
                order=idx,
                is_published=True
            )