"""Тесты подтягивания всех сообщений Wazzup, включая эхо ответов из других мессенджеров."""
import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import GlobalSettings, UserProfile
from crm.models import Company, ContactPerson, Deal
from messaging.counters import message_counts
from messaging.models import Channel, Message


class WazzupEchoTests(TestCase):
    def setUp(self):
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['crm', 'messaging']})
        self.user = User.objects.create_superuser('waz_admin', 'admin@example.com', 'pass')
        UserProfile.objects.get_or_create(user=self.user)
        self.client.force_login(self.user)

        self.company = Company.objects.create(name='ООО Ромашка')
        self.deal = Deal.objects.create(
            company=self.company, title='ДТ', index='26-DT-1',
            work_type='DT', closing_status='open',
        )
        self.contact = ContactPerson.objects.create(
            company=self.company, full_name='Иван Петров',
            phone='+7 (916) 123-45-67', external_chat_id='79161234567@c.us',
        )
        self.channel = Channel.objects.create(
            name='Wazzup TG', channel_type='telegram',
            wazzup_api_key='key', wazzup_channel_id='waz-chan-1',
        )

    def _post_webhook(self, messages):
        resp = self.client.post(
            reverse('wazzup_webhook'),
            data=json.dumps({'messages': messages}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200, resp.content)

    def _inbound(self, message_id='in-1', text='Документы готовы?'):
        return {
            'isEcho': False, 'type': 'text', 'channelId': 'waz-chan-1',
            'chatId': '79161234567@c.us', 'chatType': 'telegramGroup',
            'messageId': message_id, 'text': text,
            'contact': {'name': 'Иван Петров', 'phone': '+7 (916) 123-45-67'},
        }

    def _echo(self, message_id='out-1', text='Да, отправляем сейчас'):
        return {
            'isEcho': True, 'type': 'text', 'channelId': 'waz-chan-1',
            'chatId': '79161234567@c.us', 'chatType': 'telegramGroup',
            'messageId': message_id, 'text': text, 'userName': 'Мария Менеджер',
            'contact': {'name': 'Иван Петров', 'phone': '+7 (916) 123-45-67'},
        }

    def test_echo_from_other_messenger_is_visible_and_closes_unanswered(self):
        self._post_webhook([self._inbound()])
        self.assertEqual(message_counts()['unanswered_count'], 1)
        self.assertEqual(message_counts()['incoming_new_count'], 1)

        self._post_webhook([self._echo()])
        out = Message.objects.get(external_id='out-1')
        self.assertEqual(out.direction, 'out')
        self.assertEqual(out.sender, 'Мария Менеджер')
        self.assertEqual(out.recipient, '79161234567@c.us')
        self.assertEqual(out.external_chat_id, '79161234567@c.us')
        self.assertEqual(out.chat_type, 'telegramGroup')
        self.assertEqual(out.contact, self.contact)
        self.assertEqual(out.company, self.company)
        self.assertEqual(out.deal, self.deal)
        self.assertTrue(out.is_read)

        # Ответ из другого мессенджера снимает статус «неотвеченного» и «нового»
        self.assertEqual(message_counts()['unanswered_count'], 0)
        self.assertEqual(message_counts()['incoming_new_count'], 0)

        # История чата и список чатов показывают ответ и клиента, а не оператора
        hist = self.client.get(reverse('get_chat_history'), {
            'channel_id': self.channel.id, 'chat_id': '79161234567@c.us',
        })
        self.assertEqual(hist.status_code, 200)
        payload = hist.json()
        self.assertEqual([m['direction'] for m in payload['messages']], ['in', 'out'])
        self.assertEqual(payload['messages'][1]['author_name'], 'Мария Менеджер')

        inbox = self.client.get(reverse('messages_inbox'))
        self.assertEqual(inbox.status_code, 200)
        self.assertContains(inbox, 'Иван Петров')

    def test_echo_deduplicates_crm_sent_message_and_enriches_it(self):
        sent = Message.objects.create(
            channel=self.channel, direction='out', sender='CRM',
            recipient='79161234567@c.us', external_chat_id='79161234567@c.us',
            text='Да, отправляем сейчас', external_id='out-9',
        )
        self._post_webhook([self._echo(message_id='out-9')])

        self.assertEqual(Message.objects.filter(external_id='out-9').count(), 1)
        sent.refresh_from_db()
        self.assertEqual(sent.contact, self.contact)
        self.assertEqual(sent.company, self.company)
        self.assertEqual(sent.deal, self.deal)
        self.assertEqual(sent.chat_type, 'telegramGroup')

    def test_repeated_echo_webhook_does_not_duplicate(self):
        self._post_webhook([self._echo()])
        self._post_webhook([self._echo()])
        self.assertEqual(Message.objects.filter(external_id='out-1').count(), 1)

    def test_echo_without_message_id_dedupes_by_text(self):
        echo = self._echo(message_id=None)
        self._post_webhook([echo])
        self._post_webhook([echo])
        self.assertEqual(
            Message.objects.filter(direction='out', text='Да, отправляем сейчас').count(), 1
        )

    def test_echo_does_not_rename_client_contact_to_operator(self):
        echo = self._echo()
        echo['contact'] = {'name': 'Мария Менеджер', 'phone': '+7 (916) 123-45-67'}
        self._post_webhook([echo])
        self.contact.refresh_from_db()
        self.assertEqual(self.contact.full_name, 'Иван Петров')
        self.assertEqual(Message.objects.get(external_id='out-1').sender, 'Мария Менеджер')
