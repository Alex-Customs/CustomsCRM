from django.core.management.base import BaseCommand

from legal.indexing import rebuild_search_vectors


class Command(BaseCommand):
    help = 'Перестроить поисковый вектор (Postgres FTS) для фрагментов НПА'

    def handle(self, *args, **opts):
        count = rebuild_search_vectors()
        self.stdout.write(self.style.SUCCESS(f'Проиндексировано фрагментов: {count}'))
