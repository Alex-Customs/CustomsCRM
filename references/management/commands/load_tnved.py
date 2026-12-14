import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
import openpyxl
from django.core.management.base import BaseCommand
from django.db import transaction
from references.models import TNVED


def parse_duty_rate(text: str) -> tuple[Decimal | None, str]:
    """Парсит тариф из Excel."""
    if not text:
        return None, ""
    text = str(text).strip()
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*%', text)
    if m:
        try:
            num = Decimal(m.group(1).replace(',', '.'))
        except InvalidOperation:
            num = None
        if "не менее" in text.lower():
            return num, text
        return num, ""
    return None, text


class Command(BaseCommand):
    help = 'Загрузка ТН ВЭД из Excel (TWS) — пакетно, быстро'

    def add_arguments(self, parser):
        parser.add_argument('file', type=str, help='Путь к .xlsx')

    def handle(self, *args, **options):
        path = Path(options['file'])
        if not path.exists():
            self.stderr.write(self.style.ERROR(f'Файл не найден: {path}'))
            return

        self.stdout.write("Чтение Excel...")
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

        # Ищем лист "ТНВЭД"
        ws = None
        for name in wb.sheetnames:
            if 'ТНВЭД' in name.upper() or 'ТН ВЭД' in name.upper():
                ws = wb[name]
                break
        if ws is None:
            ws = wb[wb.sheetnames[1]] if len(wb.sheetnames) > 1 else wb.active

        # Загружаем существующие коды одним запросом (dict code -> obj)
        self.stdout.write("Загрузка существующих кодов из БД...")
        existing = {obj.code: obj for obj in TNVED.objects.all()}
        self.stdout.write(f"В БД уже: {len(existing)} кодов")

        to_create = []
        to_update = []
        created = updated = skipped = 0
        batch_size = 2000

        self.stdout.write("Обработка строк...")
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
            parent_code = code[:4]

            if code in existing:
                obj = existing[code]
                obj.description = description
                obj.parent_code = parent_code
                obj.duty_rate = duty_rate
                obj.duty_rate_text = duty_rate_text
                obj.is_active = True
                to_update.append(obj)
                updated += 1
            else:
                to_create.append(TNVED(
                    code=code,
                    description=description,
                    parent_code=parent_code,
                    duty_rate=duty_rate,
                    duty_rate_text=duty_rate_text,
                    is_active=True,
                ))
                created += 1
                existing[code] = None  # чтобы не создать дубль, если код встретится дважды

            # Сброс батча
            if len(to_create) >= batch_size:
                with transaction.atomic():
                    TNVED.objects.bulk_create(to_create, ignore_conflicts=True)
                to_create.clear()

            if len(to_update) >= batch_size:
                with transaction.atomic():
                    TNVED.objects.bulk_update(
                        to_update,
                        ['description', 'parent_code', 'duty_rate', 'duty_rate_text', 'is_active']
                    )
                to_update.clear()

            if row_num % 5000 == 0:
                self.stdout.write(f"  строк: {row_num}, создано: {created}, обновлено: {updated}")

        # Остатки
        if to_create:
            with transaction.atomic():
                TNVED.objects.bulk_create(to_create, ignore_conflicts=True)
        if to_update:
            with transaction.atomic():
                TNVED.objects.bulk_update(
                    to_update,
                    ['description', 'parent_code', 'duty_rate', 'duty_rate_text', 'is_active']
                )

        wb.close()
        self.stdout.write(self.style.SUCCESS(
            f"\nГотово: создано {created}, обновлено {updated}, пропущено {skipped}"
        ))