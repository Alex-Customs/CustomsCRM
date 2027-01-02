import datetime

from django.contrib.auth.models import User
from django.utils import timezone

from core.models import Child, UserProfile
from .models import Task


def _birthday_in_window(birth_date, today, days_ahead):
    if not birth_date:
        return None
    bday = birth_date.replace(year=today.year)
    if bday < today:
        bday = bday.replace(year=today.year + 1)
    days_left = (bday - today).days
    if 0 <= days_left <= days_ahead:
        return bday, days_left
    return None


def _task_exists(marker, assignee, *, due_date=None, name_hint=None):
    qs = Task.objects.filter(assigned_to=assignee)
    if qs.filter(description__contains=marker).exists():
        return True
    # Backward compat: old HR page created tasks without marker.
    if due_date and name_hint:
        if qs.filter(due_date__date=due_date, description__contains=name_hint).exists():
            return True
    return False


def _create_task(*, assignee, author, due_date, description, marker, name_hint=None):
    full_description = f"{description} {marker}".strip()
    due_day = due_date.date() if hasattr(due_date, 'date') else due_date
    if _task_exists(marker, assignee, due_date=due_day, name_hint=name_hint):
        return False
    Task.objects.create(
        deal=None,
        description=full_description,
        due_date=due_date,
        assigned_to=assignee,
        assigned_by=author,
        task_type='other',
        is_personal=False,
    )
    return True


def ensure_birthday_tasks(days_ahead=3, today=None):
    """Create birthday reminder tasks for employees and their children.

    Idempotent: tasks are marked with a hidden token [BIRTHDAY:...:YYYY].
    """
    today = today or timezone.localdate()
    director = User.objects.filter(is_superuser=True, is_active=True).order_by('id').first()
    if not director:
        director = User.objects.filter(is_staff=True, is_active=True).order_by('id').first()
    if not director:
        return {'created': 0, 'assignee': None}

    created = 0

    profiles = (UserProfile.objects.filter(birth_date__isnull=False, user__is_active=True).select_related('user').only('id', 'birth_date', 'user_id', 'user__id', 'user__first_name', 'user__last_name', 'user__username'))
    for profile in profiles:
        info = _birthday_in_window(profile.birth_date, today, days_ahead)
        if not info:
            continue
        bday, days_left = info
        emp_name = profile.user.get_full_name() or profile.user.username
        marker = f"[BIRTHDAY:employee:{profile.user_id}:{bday.year}]"
        due_dt = timezone.make_aware(datetime.datetime.combine(bday, datetime.time(9, 0)))
        desc = f"Поздравить с днём рождения: {emp_name} ({bday.strftime('%d.%m')})"
        if _create_task(assignee=director, author=director, due_date=due_dt, description=desc, marker=marker, name_hint=emp_name):
            created += 1

    children = (Child.objects.filter(birth_date__isnull=False, employee__user__is_active=True).select_related('employee__user').only('id', 'name', 'birth_date', 'employee__id', 'employee__user_id', 'employee__user__id', 'employee__user__first_name', 'employee__user__last_name', 'employee__user__username'))
    for child in children:
        info = _birthday_in_window(child.birth_date, today, days_ahead)
        if not info:
            continue
        bday, days_left = info
        parent = child.employee.user
        parent_name = parent.get_full_name() or parent.username
        marker = f"[BIRTHDAY:child:{child.id}:{bday.year}]"
        due_dt = timezone.make_aware(datetime.datetime.combine(bday, datetime.time(9, 0)))
        desc = f"Поздравить ребёнка сотрудника {parent_name} с днём рождения: {child.name} ({bday.strftime('%d.%m')})"
        if _create_task(assignee=director, author=director, due_date=due_dt, description=desc, marker=marker, name_hint=child.name):
            created += 1

    return {'created': created, 'assignee': director.id}
