"""Счётчики задач для подсветки в сайдбаре."""
from datetime import timedelta

from django.utils import timezone

from crm.models import Task

SOON_MINUTES = 30


def task_badge_counts(user):
    """Вернуть количество задач на сегодня, в ближайшие 30 минут и просроченных."""
    if not user or not user.is_authenticated:
        return {'today_tasks_count': 0, 'soon_tasks_count': 0, 'overdue_tasks_count': 0}

    now = timezone.now()
    soon = now + timedelta(minutes=SOON_MINUTES)
    qs = Task.objects.filter(assigned_to=user, is_completed=False)
    return {
        'today_tasks_count': qs.filter(due_date__date=now.date()).count(),
        'soon_tasks_count': qs.filter(due_date__gte=now, due_date__lte=soon).count(),
        'overdue_tasks_count': qs.filter(due_date__lt=now).count(),
    }
