"""Тесты массовой отметки «не требует ответа»."""
import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import GlobalSettings, UserProfile
from crm.models import Company, Deal
from messaging.counters import message_counts
from messaging.models import Channel, Message


class BulkNoReplyNeededTests(TestCase):
    def setUp(self):
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['crm', 'messaging']})
        self.user = User.objects.create_superuser('bulk_admin', 'admin@example.com', 'pass')
        UserProfile.objects.get_or_create(user=self.user)
        self.client.force_login(self.user)

        self.company = Company.objects.create(name='ООО Ромашка')
        self.deal = Deal.objects.create(
            company=self.company, title='ДТ', index='26-DT-1',
            work_type='DT', closing_status='open',
        )
        self.channel = Channel.objects.create(
            name='Wazzup TG', channel_type='telegram', wazzup_channel_id='waz-chan-1',
        )
        self.m1 = Message.objects.create(
            channel=self.channel, direction='in', sender='Иван', recipient='CRM',
            text='Первый', external_chat_id='chat-1', deal=self.deal,
        )
        self.m2 = Message.objects.create(
            channel=self.channel, direction='in', sender='Пётр', recipient='CRM',
            text='Второй', external_chat_id='chat-2', deal=self.deal,
        )
        self.m3 = Message.objects.create(
            channel=self.channel, direction='in', sender='Иван', recipient='CRM',
            text='Третий', external_chat_id='chat-1', deal=self.deal, no_reply_needed=True,
        )
        self.replied = Message.objects.create(
            channel=self.channel, direction='in', sender='Иван', recipient='CRM',
            text='Уже отвечено', external_chat_id='chat-3', deal=self.deal,
        )
        Message.objects.create(
            channel=self.channel, direction='out', sender='CRM', recipient='chat-3',
            text='Ответ', external_chat_id='chat-3', deal=self.deal,
        )

    def _post(self, payload):
        return self.client.post(
            reverse('bulk_no_reply_needed'),
            data=json.dumps(payload),
            content_type='application/json',
        )

    def test_bulk_mark_and_unmark(self):
        self.assertEqual(message_counts()['unanswered_count'], 2)
        self.assertEqual(message_counts()['no_reply_needed_count'], 1)

        resp = self._post({'action': 'mark'})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['status'], 'success')
        self.assertEqual(data['updated'], 2)
        self.assertEqual(data['unanswered_count'], 0)
        self.assertEqual(data['no_reply_needed_count'], 3)

        self.m1.refresh_from_db()
        self.m2.refresh_from_db()
        self.m3.refresh_from_db()
        self.replied.refresh_from_db()
        self.assertTrue(self.m1.no_reply_needed)
        self.assertTrue(self.m2.no_reply_needed)
        self.assertTrue(self.m3.no_reply_needed)
        self.assertFalse(self.replied.no_reply_needed)

        inbox = self.client.get(reverse('messages_inbox'))
        self.assertEqual(inbox.status_code, 200)
        self.assertContains(inbox, 'Вернуть «Ждут ответа»')
        self.assertNotContains(inbox, 'Снять все «Ждут ответа»')

        resp = self._post({'action': 'unmark'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['updated'], 3)
        # m3 тоже возвращается в «Ждут ответа» вместе с m1 и m2
        self.assertEqual(resp.json()['unanswered_count'], 3)
        self.assertEqual(resp.json()['no_reply_needed_count'], 0)
        self.m1.refresh_from_db()
        self.m3.refresh_from_db()
        self.replied.refresh_from_db()
        self.assertFalse(self.m1.no_reply_needed)
        self.assertFalse(self.m3.no_reply_needed)
        self.assertFalse(self.replied.no_reply_needed)

    def test_bulk_actions_respect_chat_scope(self):
        resp = self._post({'action': 'mark', 'channel_id': self.channel.id, 'chat_id': 'chat-1'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['updated'], 1)
        self.m1.refresh_from_db()
        self.m2.refresh_from_db()
        self.assertTrue(self.m1.no_reply_needed)
        self.assertFalse(self.m2.no_reply_needed)

        resp = self._post({'action': 'unmark', 'message_ids': [self.m1.id]})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['updated'], 1)
        self.m1.refresh_from_db()
        self.assertFalse(self.m1.no_reply_needed)

    def test_invalid_action_and_method(self):
        self.assertEqual(self._post({'action': 'unknown'}).status_code, 400)
        self.assertEqual(self.client.get(reverse('bulk_no_reply_needed')).status_code, 405)
