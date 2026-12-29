"""Тесты подсветки задач и кнопки «Назад» в предшествующий раздел."""
from datetime import datetime, timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import GlobalSettings, UserProfile
from crm.models import Company, Deal, Task
from crm.services_task_badges import task_badge_counts


class TaskBadgeTests(TestCase):
    def setUp(self):
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['crm']})
        self.user = User.objects.create_superuser('task_user', 'u@example.com', 'pass')
        UserProfile.objects.get_or_create(user=self.user)
        self.client.force_login(self.user)
        self.company = Company.objects.create(name='ООО Тест')
        self.deal = Deal.objects.create(
            company=self.company, title='Сделка', index='26-DT-99', work_type='DT',
            responsible=self.user,
        )

    def _task(self, description, due, is_completed=False):
        return Task.objects.create(
            description=description, due_date=due, assigned_to=self.user,
            assigned_by=self.user, is_completed=is_completed, deal=self.deal,
        )

    def test_counts_today_soon_and_overdue(self):
        frozen = timezone.make_aware(datetime(2026, 6, 15, 12, 0, 0))
        with patch('crm.services_task_badges.timezone.now', return_value=frozen):
            self._task('Через 10 минут', frozen + timedelta(minutes=10))
            self._task('Через 2 часа', frozen + timedelta(hours=2))
            self._task('Выполненная через 5 минут', frozen + timedelta(minutes=5), is_completed=True)
            self._task('Просроченная', frozen - timedelta(days=1))

            counts = task_badge_counts(self.user)
            self.assertEqual(counts['today_tasks_count'], 2)
            self.assertEqual(counts['soon_tasks_count'], 1)
            self.assertEqual(counts['overdue_tasks_count'], 1)

    def test_soon_and_overdue_badges_in_sidebar_and_api(self):
        frozen = timezone.make_aware(datetime(2026, 6, 15, 12, 0, 0))
        with patch('crm.services_task_badges.timezone.now', return_value=frozen):
            self._task('Срочная', frozen + timedelta(minutes=10))
            self._task('Просроченная', frozen - timedelta(hours=2))
            self._task('Позже', frozen + timedelta(days=2))

            api = self.client.get('/api/unread-count/')
            self.assertEqual(api.status_code, 200)
            self.assertEqual(api.json()['today_tasks_count'], 2)
            self.assertEqual(api.json()['soon_tasks_count'], 1)
            self.assertEqual(api.json()['overdue_tasks_count'], 1)

            page = self.client.get(reverse('deals'))
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, 'id="today-tasks-badge"')
            self.assertContains(page, 'task-badge-soon')
            self.assertContains(page, 'id="overdue-tasks-badge"')

    def test_task_rows_highlighted_in_my_tasks(self):
        now = timezone.now()
        self._task('Срочная', now + timedelta(minutes=10))
        self._task('Просроченная', now - timedelta(days=1))

        resp = self.client.get(reverse('my_tasks'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'task-row-soon')
        self.assertContains(resp, 'task-row-overdue')

    def test_back_link_points_to_previous_section(self):
        resp = self.client.get(reverse('deal_add_invoice', args=[self.deal.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, f'href="{reverse("deal_detail", args=[self.deal.id])}"')
        self.assertNotContains(resp, 'history.back')

        resp = self.client.get(reverse('deal_detail', args=[self.deal.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, f'href="{reverse("deals")}?view=kanban"')
        self.assertNotContains(resp, 'history.back')
