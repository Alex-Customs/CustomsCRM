import json, os
from django.core.management.base import BaseCommand
from django.conf import settings
from quizzes.models import QuestionBlock, ChecklistQuestion, ChecklistAnswer


class Command(BaseCommand):
    help = 'Импорт вопросов чек-листа из JSON в отдельные модели'

    def handle(self, *args, **kwargs):
        files = {
            'section1.json': ('sec1', 'Раздел 1. Проверка запроса'),
            'section2.json': ('sec2', 'Раздел 2. Подготовка ДТ'),
            'section3.json': ('sec3', 'Раздел 3. Проверка ДТ'),
            'section4.json': ('sec4', 'Раздел 4. Разное'),
        }
        for filename, (section, title) in files.items():
            path = os.path.join(settings.BASE_DIR, 'data', 'questions', filename)
            if not os.path.exists(path):
                self.stdout.write(self.style.ERROR(f'Нет файла: {path}'))
                continue
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            block = QuestionBlock.objects.filter(section=section).first()
            if not block:
                self.stdout.write(self.style.ERROR(f'Нет QuestionBlock для {section}'))
                continue

            for idx, q in enumerate(data):
                # image из JSON: 'images/что надо клиенту.png' -> 'quiz/что надо клиенту.png'
                # (если файлы лежат в media/quiz/)
                image_rel = q.get('image') or ''
                if image_rel:
                    image_rel = 'quiz/' + os.path.basename(image_rel)
                else:
                    image_rel = None

                cq, _ = ChecklistQuestion.objects.update_or_create(
                    block=block, ext_id=q.get('id'),
                    defaults={
                        'text': q.get('text', ''),
                        'title': q.get('title', '') or '',
                        'order': idx,
                        'image': image_rel,
                    },
                )
                # ответы
                for j, ans in enumerate(q.get('answers', [])):
                    next_id_val = ans.get('next')
                    next_q_obj = None
                    if next_id_val and next_id_val not in ('to_main', 'to_section2', 'to_section3', 'to_section4', 'goto_ref', 'retry'):
                        next_q_obj = ChecklistQuestion.objects.filter(block=block, ext_id=next_id_val).first()
                    ChecklistAnswer.objects.update_or_create(
                        question=cq, label=ans.get('label'),
                        defaults={
                            'type': ans.get('type', 'next'),
                            'next_question': next_q_obj,
                            'next_id': next_id_val,
                            'message': ans.get('message'),
                            'order': j,
                        },
                    )
            self.stdout.write(self.style.SUCCESS(f'{filename}: {len(data)} вопросов импортировано'))