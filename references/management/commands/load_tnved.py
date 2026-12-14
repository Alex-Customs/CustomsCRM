import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
import openpyxl
from django.core.management.base import BaseCommand
from django.utils import timezone
from references.models import TNVED


def parse_duty_rate(text: str) -> tuple[Decimal | None, str]:
    """
    Парсит тариф из Excel.
    "0%" → (Decimal("0"), "")
    "5%" → (Decimal("5"), "")
    "50%, но не менее 1 EUR за 1 кг" → (Decimal("50"), "50%, но не менее 1 EUR за 1 кг")
    "15%, но не менее 0.15 EUR за 1 кг" → (Decimal("15"), "...")
    """
    if not text:
        return None, ""
    text = str(text).strip()
    # Ищем первое число перед %
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*%', text)
    if m:
        try:
            num = Decimal(m.group(1).replace(',', '.'))
        except InvalidOperation:
            num = None
        # Если есть "но не менее" — сохраняем текст
        if "не менее" in text.lower():
            return num, text
        return num, ""
    return None, text


class Command(BaseCommand):
    help = 'Загрузка ТН ВЭД из Excel (TWS)'

    def add_arguments(self, parser):
        parser.add_argument('file', type=str, help='Путь к .xlsx')

    def handle(self, *args, **options):
        path = Path(options['file'])
        if not path.exists():
            self.stderr.write(self.style.ERROR(f'Файл не найден: {path}'))
            return

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

        # Ищем лист "ТНВЭД"
        ws = None
        for name in wb.sheetnames:
            if 'ТНВЭД' in name.upper() or 'ТН ВЭД' in name.upper():
                ws = wb[name]
                break
        if ws is None:
            ws = wb[wb.sheetnames[1]]  # второй лист по умолчанию

        created = updated = skipped = 0
        today = timezone.now().date()

        # Читаем со 2-й строки (1-я — заголовки)
        for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not row or len(row) < 3:
                skipped += 1
                continue

            code = str(row[0]).strip() if row[0] else ''
            description = str(row[1]).strip() if row[1] else ''
            tariff_text = str(row[2]).strip() if row[2] else ''

            if not code or not code.isdigit() or len(code) < 4:
                skipped += 1
                continue

            duty_rate, duty_rate_text = parse_duty_rate(tariff_text)

            obj, is_new = TNVED.objects.update_or_create(
                code=code,
                defaults={
                    'description': description,
                    'parent_code': code[:4],
                    'duty_rate': duty_rate,
                    'duty_rate_text': duty_rate_text,
                    'is_active': True,
                },
            )
            if is_new:
                created += 1
            else:
                updated += 1

        self.stdout.write(self.style.SUCCESS(
            f"\nГотово: создано {created}, обновлено {updated}, пропущено {skipped}"
        ))