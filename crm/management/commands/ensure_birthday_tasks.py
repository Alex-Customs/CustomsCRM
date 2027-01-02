from django.core.management.base import BaseCommand

from crm.services_birthdays import ensure_birthday_tasks


class Command(BaseCommand):
    help = 'Create congratulation tasks for upcoming employee/child birthdays (idempotent).'

    def add_arguments(self, parser):
        parser.add_argument('--days-ahead', type=int, default=7, help='How many days ahead to create reminders for (default: 7).')

    def handle(self, *args, **options):
        days_ahead = options['days_ahead']
        result = ensure_birthday_tasks(days_ahead=days_ahead)
        created = result.get('created', 0)
        assignee = result.get('assignee')
        self.stdout.write(self.style.SUCCESS(
            f'Birthday tasks ensured (days_ahead={days_ahead}, created={created}, assignee={assignee}).'
        ))
