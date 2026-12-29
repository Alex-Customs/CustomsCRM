"""Создание папок сделок, синхронизация документов и очистка локальных копий."""
from django.core.management.base import BaseCommand

from crm import services_yandex_disk as ydisk
from crm.models import Deal, Document


class Command(BaseCommand):
    help = 'Синхронизировать папки сделок и документы CRM с Яндекс.Диском'

    def add_arguments(self, parser):
        parser.add_argument('--deals-only', action='store_true',
                            help='Только создать папки сделок, без загрузки документов')
        parser.add_argument('--force', action='store_true',
                            help='Повторно загрузить все документы')
        parser.add_argument('--prune-local', action='store_true',
                            help='Удалить локальные копии, срок хранения которых истёк')
        parser.add_argument('--dry-run', action='store_true',
                            help='Показать что будет сделано, без изменений')

    def handle(self, *args, **options):
        if not ydisk.is_configured():
            self.stdout.write(self.style.WARNING(
                'Яндекс.Диск не настроен: задайте YANDEX_DISK_TOKEN '
                'или YANDEX_DISK_LOGIN + YANDEX_DISK_APP_PASSWORD в .env'
            ))
            return

        dry_run = options['dry_run']

        if options['deals_only']:
            count = 0
            for deal in Deal.objects.select_related('company').iterator():
                if not dry_run:
                    ydisk.ensure_deal_folder(deal)
                count += 1
            self.stdout.write(self.style.SUCCESS(
                f'Папки для {count} сделок {"проверены (dry-run)" if dry_run else "созданы"}.'
            ))
            return

        uploaded = skipped = errors = 0
        for doc in Document.objects.select_related('deal__company').order_by('id').iterator():
            if dry_run:
                self.stdout.write(f'[dry-run] {doc.deal.index} / {doc.file.name}')
                skipped += 1
                continue
            result = ydisk.sync_document(doc, force=options['force'])
            status = result['status']
            if status == 'uploaded':
                uploaded += 1
            elif status == 'error':
                errors += 1
                self.stdout.write(self.style.ERROR(
                    f'Документ #{doc.id} ({doc.deal.index}): {result.get("error")}'
                ))
            else:
                skipped += 1

        self.stdout.write(self.style.SUCCESS(
            f'Загружено: {uploaded}, пропущено: {skipped}, ошибок: {errors}'
        ))

        if options['prune_local']:
            deleted = ydisk.prune_expired_local_copies(dry_run=dry_run)
            self.stdout.write(self.style.SUCCESS(
                f'Локальных копий {"будет удалено" if dry_run else "удалено"}: {deleted}'
            ))
