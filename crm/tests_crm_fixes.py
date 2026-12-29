import json
import os
import shutil
import tempfile
from html.parser import HTMLParser
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import GlobalSettings, UserProfile
from crm.forms import BrokerContractForm, BrokerInvoiceForm
from crm.models import (
    Broker, BrokerContract, BrokerInvoice, Company, ContactPerson, Deal, DealLink,
)
from messaging.counters import message_counts, unanswered_messages_qs
from messaging.models import Channel, Message


class CrmFixesTests(TestCase):
    def setUp(self):
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['crm']})
        self.user = User.objects.create_superuser('crmfix_admin', 'admin@example.com', 'pass')
        self.profile, _ = UserProfile.objects.get_or_create(user=self.user)
        self.client.force_login(self.user)

        self.company = Company.objects.create(name='ООО Ромашка', email='info@romashka.ru')
        self.broker = Broker.objects.create(name='ИП Брокеров')
        self.contract = BrokerContract.objects.create(
            broker=self.broker, company=self.company,
            contract_number='15/2026', contract_date=timezone.now().date(),
        )
        self.deal1 = Deal.objects.create(
            company=self.company, title='ДТ партия 1', index='26-DT-1',
            work_type='DT', amount=150000, broker=self.broker, closing_status='open',
        )
        self.deal2 = Deal.objects.create(
            company=self.company, title='ДТС партия 1', index='26-DTS-1',
            work_type='SERT', amount=50000, closing_status='open',
        )
        self.deal_closed = Deal.objects.create(
            company=self.company, title='Закрытая', index='26-DT-0',
            work_type='DT', closing_status='won',
        )
        self.contact = ContactPerson.objects.create(
            company=self.company, full_name='Иван Петров',
            phone='+7 (916) 123-45-67', external_chat_id='79161234567@c.us',
        )
        self.channel = Channel.objects.create(
            name='Wazzup TG', channel_type='telegram',
            wazzup_api_key='key', wazzup_channel_id='waz-chan-1',
        )

    # --- 1/2: счёт подтягивает договор и брокера ---
    def test_invoice_autofill_from_deal_on_get_and_post(self):
        resp = self.client.get(reverse('deal_add_invoice', args=[self.deal2.id]))
        self.assertEqual(resp.status_code, 200)
        form = resp.context['form']
        self.assertEqual(form.initial['broker'], self.broker)
        self.assertEqual(form.initial['contract'], self.contract)
        self.assertEqual(form.initial['company'], self.company)

        resp = self.client.post(reverse('deal_add_invoice', args=[self.deal2.id]), {
            'invoice_number': '101',
            'invoice_date': timezone.now().date().isoformat(),
            'amount': '50000.00',
        })
        self.assertEqual(resp.status_code, 302)
        inv = BrokerInvoice.objects.get(invoice_number='101')
        self.assertEqual(inv.broker, self.broker)
        self.assertEqual(inv.contract, self.contract)
        self.assertEqual(inv.deal, self.deal2)
        self.assertEqual(inv.company, self.company)

    def test_invoice_autofill_in_registry_form_on_post(self):
        resp = self.client.post(reverse('invoice_registry_edit'), {
            'deal': self.deal1.id,
            'invoice_number': '102',
            'invoice_date': timezone.now().date().isoformat(),
            'amount': '150000.00',
        })
        self.assertEqual(resp.status_code, 302)
        inv = BrokerInvoice.objects.get(invoice_number='102')
        self.assertEqual(inv.broker, self.broker)
        self.assertEqual(inv.contract, self.contract)

    def test_print_invoice_shows_contract(self):
        inv = BrokerInvoice.objects.create(
            broker=self.broker, contract=self.contract, deal=self.deal1,
            company=self.company, invoice_number='77', amount=100,
        )
        resp = self.client.get(reverse('print_invoice', args=[inv.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertIn('15/2026', resp.content.decode('utf-8'))

    def test_broker_contract_form_edit_no_attribute_error(self):
        form = BrokerContractForm(instance=self.contract)
        self.assertEqual(form.instance.pk, self.contract.pk)

    # --- 3: журнал работ внутри реестра ---
    def test_registry_default_is_worklog_and_old_url_redirects(self):
        resp = self.client.get(reverse('deal_registry'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'crm/work_log.html')
        self.assertEqual(resp.context['active_tab'], 'summary')

        resp = self.client.get(reverse('work_log') + '?tab=history')
        self.assertRedirects(resp, reverse('deal_registry') + '?tab=history')

    def test_sidebar_only_has_registry_link(self):
        resp = self.client.get(reverse('deal_registry'))
        html = resp.content.decode('utf-8')
        self.assertIn(reverse('deal_registry'), html)
        self.assertEqual(html.count('Журнал работ</a>'), 0)

    # --- 4: связи сделок ---
    def test_deal_link_create_and_registry(self):
        resp = self.client.post(reverse('deal_link_add', args=[self.deal1.id]), {
            'from_deal': self.deal1.id,
            'to_deal': self.deal2.id,
            'relation_type': 'dt_dts',
            'comment': 'ДТС к этой ДТ',
        })
        self.assertEqual(resp.status_code, 302)
        link = DealLink.objects.get()
        self.assertEqual(link.from_deal, self.deal1)
        self.assertEqual(link.to_deal, self.deal2)

        resp = self.client.get(reverse('deal_registry') + '?tab=links')
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'crm/deal_registry.html')
        self.assertIn('26-DTS-1', resp.content.decode('utf-8'))

        resp = self.client.get(reverse('deal_detail', args=[self.deal1.id]))
        self.assertIn('26-DTS-1', resp.content.decode('utf-8'))

        resp = self.client.post(reverse('deal_link_delete', args=[link.id]), {'deal_id': self.deal1.id})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(DealLink.objects.count(), 0)

    # --- 5: авто-привязка входящих и отклонение ---
    def test_wazzup_inbound_attaches_to_all_open_deals_of_company(self):
        body = {'messages': [{
            'isEcho': False, 'type': 'text',
            'channelId': 'waz-chan-1', 'chatId': '79161234567@c.us',
            'chatType': 'telegramGroup', 'messageId': 'm-1',
            'text': 'Документы готовы',
            'contact': {'name': 'Иван Петров', 'phone': '+7 (916) 123-45-67'},
        }]}
        resp = self.client.post(
            reverse('wazzup_webhook'), data=json.dumps(body), content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        msgs = Message.objects.filter(direction='in', external_id='m-1')
        self.assertEqual(msgs.count(), 2)
        self.assertEqual(set(msgs.values_list('deal_id', flat=True)), {self.deal1.id, self.deal2.id})
        self.assertEqual(set(msgs.values_list('chat_type', flat=True)), {'telegramGroup'})

        # Повторный вебхук с тем же messageId не создаёт дублей
        self.client.post(reverse('wazzup_webhook'), data=json.dumps(body), content_type='application/json')
        self.assertEqual(Message.objects.filter(external_id='m-1').count(), 2)

    def test_reject_message_only_affects_one_deal_copy(self):
        body = {'messages': [{
            'isEcho': False, 'type': 'text',
            'channelId': 'waz-chan-1', 'chatId': '79161234567@c.us',
            'chatType': 'telegramGroup', 'messageId': 'm-2', 'text': 'Спам',
        }]}
        self.client.post(reverse('wazzup_webhook'), data=json.dumps(body), content_type='application/json')
        msg = Message.objects.filter(external_id='m-2', deal=self.deal1).get()
        resp = self.client.post(reverse('reject_message', args=[msg.id]))
        self.assertEqual(resp.status_code, 200)
        msg.refresh_from_db()
        self.assertTrue(msg.is_rejected)
        self.assertFalse(Message.objects.get(external_id='m-2', deal=self.deal2).is_rejected)

        html = self.client.get(reverse('deal_detail', args=[self.deal1.id])).content.decode('utf-8')
        self.assertNotIn(f'id="deal-msg-{msg.id}"', html)

    def test_telegram_webhook_uses_company_contact(self):
        body = {'message': {
            'message_id': 42,
            'chat': {'id': '79161234567@c.us', 'type': 'group'},
            'from': {'first_name': 'Иван', 'username': 'ivan'},
            'text': 'Здравствуйте',
        }}
        resp = self.client.post(
            reverse('telegram_webhook', args=[self.channel.id]),
            data=json.dumps(body), content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        msgs = Message.objects.filter(external_id='42')
        self.assertEqual(msgs.count(), 2)
        self.assertEqual(msgs.first().chat_type, 'group')

    # --- 6: Wazzup отвечает в исходный чат/группу ---
    @patch('crm.views.requests.post')
    def test_send_from_deal_reuses_inbound_chat_type(self, mock_post):
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {'messageId': 'out-1'}
        Message.objects.create(
            channel=self.channel, direction='in',
            sender='Иван', recipient='CRM', text='Вопрос из группы',
            external_chat_id='-100123456@c.us', chat_type='telegramGroup',
            contact=self.contact, company=self.company, deal=self.deal1,
        )
        resp = self.client.post(reverse('send_message_from_deal', args=[self.deal1.id]), {
            'channel': self.channel.id,
            'recipient': '-100123456@c.us',
            'text': 'Ответ из CRM',
        })
        self.assertEqual(resp.status_code, 302)
        payload = mock_post.call_args.kwargs['json']
        self.assertEqual(payload['chatType'], 'telegramGroup')
        self.assertEqual(payload['chatId'], '-100123456@c.us')

    # --- 7: поиск по сообщениям и сделки из чата ---
    def test_chat_history_search_text_and_attachment_name_and_deals(self):
        chat_id = '-100123456@c.us'
        msg1 = Message.objects.create(
            channel=self.channel, direction='in', sender='Иван', recipient='CRM',
            external_chat_id=chat_id, chat_type='telegroup',
            text='Документы готовы', deal=self.deal1,
            attachments=json.dumps([
                {'name': 'ДТ_15_2026.pdf', 'url': 'https://example.com/dt.pdf', 'type': 'document'},
            ]),
        )
        msg2 = Message.objects.create(
            channel=self.channel, direction='in', sender='Иван', recipient='CRM',
            external_chat_id=chat_id, chat_type='telegroup',
            text='Проверка отправки', deal=self.deal2,
        )

        resp = self.client.get(reverse('get_chat_history'), {
            'channel_id': self.channel.id, 'chat_id': chat_id, 'q': 'ДТ_15',
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual([m['id'] for m in data['messages']], [msg1.id])
        self.assertEqual(len(data['deals']), 2)
        self.assertEqual(data['create_deal_url'], reverse('create_deal_from_message', args=[msg2.id]))

        resp = self.client.get(reverse('get_chat_history'), {
            'channel_id': self.channel.id, 'chat_id': chat_id, 'q': 'отправки',
        })
        self.assertEqual(len(resp.json()['messages']), 1)
        self.assertNotEqual(resp.json()['messages'][0]['id'], msg1.id)

        # Без поиска сообщения помечаются прочитанными
        self.assertFalse(Message.objects.get(id=msg1.id).is_read)
        resp = self.client.get(reverse('get_chat_history'), {
            'channel_id': self.channel.id, 'chat_id': chat_id,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()['messages']), 2)
        self.assertTrue(Message.objects.get(id=msg1.id).is_read)

    def test_chat_history_create_deal_url_without_deals(self):
        resp = self.client.get(reverse('get_chat_history'), {
            'channel_id': self.channel.id, 'chat_id': '-100999999@c.us',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['deals'], [])
        self.assertEqual(resp.json()['create_deal_url'], reverse('deal_create'))

    def test_chat_history_finds_deals_by_contact_and_searches_attachment_type(self):
        msg = Message.objects.create(
            channel=self.channel, direction='in', sender='Иван Петров', recipient='CRM',
            external_chat_id=self.contact.external_chat_id, chat_type='whatsapp',
            text='Привет',
            attachments=json.dumps([{'name': 'scan.pdf', 'url': 'https://example.com/scan.pdf', 'type': 'document'}]),
        )
        resp = self.client.get(reverse('get_chat_history'), {
            'channel_id': self.channel.id, 'chat_id': self.contact.external_chat_id,
            'q': 'document',
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual([m['id'] for m in data['messages']], [msg.id])
        self.assertEqual({d['id'] for d in data['deals']}, {self.deal1.id, self.deal2.id})
        self.assertEqual(data['create_deal_url'], reverse('create_deal_from_message', args=[msg.id]))

    def test_messages_inbox_has_chat_and_message_search(self):
        gs = GlobalSettings.objects.get(id=1)
        gs.modules_enabled = list(set(gs.modules_enabled or []) | {'messaging'})
        gs.save(update_fields=['modules_enabled'])
        resp = self.client.get(reverse('messages_inbox'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('id="chat-list-search"', html)
        self.assertIn('id="chat-message-search"', html)
        self.assertIn('id="chat-deals-btn"', html)
        self.assertIn('id="chat-input-zone"', html)
        self.assertIn('setupMessageDropzone', html)

    # --- 8: несколько вложений (вставка скриншотов / drag&drop) ---
    @patch('crm.views.send_wazzup_message')
    def test_send_message_view_accepts_multiple_attachments_and_text(self, mock_send):
        tmp = tempfile.mkdtemp()
        try:
            with override_settings(MEDIA_ROOT=tmp):
                mock_send.return_value = {'success': True, 'message_id': 'out-1', 'chatType': 'telegroup'}
                Message.objects.create(
                    channel=self.channel, direction='in', sender='Иван', recipient='CRM',
                    external_chat_id='-100123456@c.us', chat_type='telegroup', text='Привет',
                )
                f1 = SimpleUploadedFile('screenshot.png', b'img1', content_type='image/png')
                f2 = SimpleUploadedFile('screenshot.png', b'img2', content_type='image/png')
                resp = self.client.post(reverse('send_message', args=[self.channel.id]), {
                    'text': 'Ответ',
                    'recipient': '-100123456@c.us',
                    'file': [f1, f2],
                })
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.json()['status'], 'success')
                self.assertEqual(mock_send.call_count, 3)
                self.assertEqual(mock_send.call_args_list[0].args[2], "crmfix_admin:\nОтвет\n---\n Таможенная CRM")
                self.assertEqual(mock_send.call_args_list[0].kwargs['chat_type'], 'telegroup')
                uris = [c.kwargs['content_uri'] for c in mock_send.call_args_list[1:]]
                self.assertEqual(len(uris), 2)
                self.assertEqual(len(set(uris)), 2)
                self.assertTrue(all(u.startswith('https://crm.e-10.ru/media/') for u in uris))
                out = Message.objects.filter(direction='out').order_by('-id').first()
                self.assertEqual(len(json.loads(out.attachments)), 2)
                attach_dir = os.path.join(tmp, 'email_attachments')
                self.assertEqual(len([n for n in os.listdir(attach_dir) if n.endswith('screenshot.png')]), 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @patch('crm.views.send_wazzup_message')
    def test_send_from_deal_accepts_multiple_attachments(self, mock_send):
        tmp = tempfile.mkdtemp()
        try:
            with override_settings(MEDIA_ROOT=tmp):
                mock_send.return_value = {'success': True, 'message_id': 'out-2', 'chatType': 'whatsapp'}
                Message.objects.create(
                    channel=self.channel, direction='in', sender='Иван', recipient='CRM',
                    external_chat_id='79161234567@c.us', chat_type='whatsapp',
                    text='Здравствуйте', deal=self.deal1,
                )
                f1 = SimpleUploadedFile('scan.pdf', b'pdf1', content_type='application/pdf')
                f2 = SimpleUploadedFile('photo.jpg', b'jpg2', content_type='image/jpeg')
                resp = self.client.post(reverse('send_message_from_deal', args=[self.deal1.id]), {
                    'channel_id': self.channel.id,
                    'recipient': '79161234567@c.us',
                    'text': 'Документы',
                    'attachments': [f1, f2],
                })
                self.assertEqual(resp.status_code, 302)
                self.assertEqual(mock_send.call_count, 3)
                self.assertTrue(all(c.kwargs['chat_type'] == 'whatsapp' for c in mock_send.call_args_list))
                out = Message.objects.filter(direction='out', deal=self.deal1).order_by('-id').first()
                self.assertEqual(len(json.loads(out.attachments)), 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_templates_have_dropzone_and_paste_support(self):
        with open('crm/templates/crm/base.html', encoding='utf-8') as f:
            base = f.read()
        self.assertIn('window.setupMessageDropzone', base)
        with open('crm/templates/crm/deal_detail.html', encoding='utf-8') as f:
            deal = f.read()
        self.assertIn('id="deal-reply-form" class="message-dropzone"', deal)
        self.assertIn('setupMessageDropzone', deal)

    def test_deal_detail_html_is_balanced_and_has_two_columns(self):
        class GridChecker(HTMLParser):
            def __init__(self):
                super().__init__()
                self.stack = []
                self.errors = []
                self.grid_depth = None
                self.grid_children = []
                self.grid_closed = False

            def handle_starttag(self, tag, attrs):
                if tag not in ('div', 'form', 'table', 'section', 'ul'):
                    return
                attrs = dict(attrs)
                if attrs.get('class') == 'deal-grid' and self.grid_depth is None:
                    self.grid_depth = len(self.stack)
                if self.grid_depth is not None and not self.grid_closed and len(self.stack) == self.grid_depth + 1:
                    self.grid_children.append(tag)
                self.stack.append(tag)

            def handle_endtag(self, tag):
                if tag not in ('div', 'form', 'table', 'section', 'ul'):
                    return
                if not self.stack:
                    self.errors.append('extra closing </%s>' % tag)
                    return
                if self.stack[-1] != tag:
                    self.errors.append('mismatched </%s> for <%s>' % (tag, self.stack[-1]))
                opened = self.stack.pop()
                if self.grid_depth is not None and len(self.stack) == self.grid_depth and opened == 'div':
                    if self.grid_children:
                        self.grid_closed = True

        resp = self.client.get(reverse('deal_detail', args=[self.deal1.id]))
        self.assertEqual(resp.status_code, 200)
        checker = GridChecker()
        checker.feed(resp.content.decode('utf-8'))
        self.assertEqual(checker.errors, [])
        self.assertEqual(checker.stack, [])
        self.assertEqual(checker.grid_children, ['div', 'div'])

    # --- Общий счёт на несколько сделок из журнала работ ---
    def test_worklog_filters_unpaid_and_company(self):
        self.deal1.is_paid = True
        self.deal1.save()
        resp = self.client.get(reverse('deal_registry') + '?tab=summary&unpaid_only=1')
        self.assertEqual(resp.status_code, 200)
        ids = [d.id for d in resp.context['deals']]
        self.assertIn(self.deal2.id, ids)
        self.assertNotIn(self.deal1.id, ids)

        resp = self.client.get(reverse('deal_registry') + f'?tab=summary&company_id={self.company.id}')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(all(d.company_id == self.company.id for d in resp.context['deals']))

        html = resp.content.decode('utf-8')
        self.assertIn('Создать общий счёт', html)
        self.assertIn('deal_ids', html)

    def test_worklog_create_combined_invoice_redirects_to_form(self):
        resp = self.client.post(reverse('deal_registry') + '?tab=summary', {
            'action': 'create_combined_invoice',
            'deal_ids': [self.deal1.id, self.deal2.id],
        })
        self.assertEqual(resp.status_code, 302)
        url = resp['Location']
        self.assertIn(reverse('invoice_registry_edit'), url)
        self.assertIn(f'deals={self.deal1.id}', url)
        self.assertIn(f'deals={self.deal2.id}', url)

        form_resp = self.client.get(url)
        self.assertEqual(form_resp.status_code, 200)
        form = form_resp.context['form']
        self.assertEqual(set(form.initial['deals']), {self.deal1.id, self.deal2.id})
        self.assertEqual(form.initial['amount'], self.deal1.amount + self.deal2.amount)
        self.assertEqual(form.initial['company'], self.company)

    def test_combined_invoice_saves_multiple_deals_and_prints_all(self):
        url = reverse('invoice_registry_edit')
        resp = self.client.get(url + f'?deals={self.deal1.id}&deals={self.deal2.id}')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['selected_deals'], [self.deal1, self.deal2])

        resp = self.client.post(url, {
            'deals': [self.deal1.id, self.deal2.id],
            'invoice_number': '500',
            'invoice_date': timezone.now().date().isoformat(),
            'amount': '200000.00',
        })
        self.assertEqual(resp.status_code, 302)
        inv = BrokerInvoice.objects.get(invoice_number='500')
        self.assertEqual(inv.broker, self.broker)
        self.assertEqual(inv.contract, self.contract)
        self.assertEqual(set(inv.all_deal_ids), {self.deal1.id, self.deal2.id})
        self.assertEqual(set(self.deal1.all_broker_invoices), {inv})
        self.assertEqual(set(self.deal2.all_broker_invoices), {inv})

        print_resp = self.client.get(reverse('print_invoice', args=[inv.id]))
        self.assertEqual(print_resp.status_code, 200)
        html = print_resp.content.decode('utf-8')
        self.assertIn(self.deal1.index, html)
        self.assertIn(self.deal2.index, html)

        registry_resp = self.client.get(reverse('deal_registry') + '?tab=invoices')
        self.assertIn(self.deal1.index, registry_resp.content.decode('utf-8'))
        self.assertIn(self.deal2.index, registry_resp.content.decode('utf-8'))

    def test_worklog_rejects_combined_invoice_for_different_companies(self):
        other = Company.objects.create(name='ООО Василёк', email='info@vas.ru')
        deal_other = Deal.objects.create(
            company=other, title='ДТ другая фирма', index='26-DT-9',
            work_type='DT', amount=20000,
        )
        resp = self.client.post(reverse('deal_registry') + '?tab=summary', {
            'action': 'create_combined_invoice',
            'deal_ids': [self.deal1.id, deal_other.id],
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(BrokerInvoice.objects.exists())


class MessageQuickFilterTests(TestCase):
    def setUp(self):
        gs, _ = GlobalSettings.objects.get_or_create(
            id=1, defaults={'modules_enabled': ['crm', 'messaging']}
        )
        gs.modules_enabled = list(set(gs.modules_enabled or []) | {'messaging'})
        gs.save(update_fields=['modules_enabled'])
        self.user = User.objects.create_superuser('filters_admin', 'admin@example.com', 'pass')
        UserProfile.objects.get_or_create(user=self.user)
        self.client.force_login(self.user)

        self.company = Company.objects.create(name='ООО Ромашка', email='info@romashka.ru')
        self.deal = Deal.objects.create(
            company=self.company, title='ДТ', index='26-DT-1',
            work_type='DT', closing_status='open',
        )
        self.channel = Channel.objects.create(name='Wazzup TG', channel_type='telegram')

    def _msg(self, direction, chat_id, text, is_read=False, deal=None):
        return Message.objects.create(
            channel=self.channel, direction=direction,
            sender='Клиент' if direction == 'in' else 'Сотрудник',
            recipient='Сотрудник' if direction == 'in' else 'Клиент',
            text=text, external_chat_id=chat_id, is_read=is_read, deal=deal,
        )

    def _make_messages(self):
        # A: новое, без сделки, ждёт ответа
        self._msg('in', 'chat-A', 'A новое', is_read=False)
        # B: прочитано, без сделки, есть ответ
        self._msg('in', 'chat-B', 'B прочитано', is_read=True)
        self._msg('out', 'chat-B', 'B ответ')
        # C: прочитано, со сделкой, ждёт ответа
        self._msg('in', 'chat-C', 'C со сделкой', is_read=True, deal=self.deal)
        # D: новое, со сделкой, есть ответ
        self._msg('in', 'chat-D', 'D новое', is_read=False, deal=self.deal)
        self._msg('out', 'chat-D', 'D ответ')

    def test_sidebar_badges_show_only_number_and_link_to_filters(self):
        self._make_messages()
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('>2</span>', html)
        self.assertNotIn('? 2', html)
        self.assertIn('id="unanswered-badge" data-quick-filter-url="/messages/?filter=unanswered"', html)
        self.assertIn('id="incoming-new-badge" data-quick-filter-url="/messages/?filter=new"', html)
        self.assertIn('id="unassigned-badge" data-quick-filter-url="/messages/unassigned/?filter=unassigned"', html)
        self.assertNotIn("setBadge(unansweredBadge, data.unanswered_count, '?')", html)

        api = self.client.get('/api/unread-count/')
        self.assertEqual(api.status_code, 200)
        data = api.json()
        self.assertEqual(data['incoming_new_count'], 2)
        self.assertEqual(data['unanswered_count'], 2)
        self.assertEqual(data['unassigned_count'], 2)

    def test_messages_inbox_quick_filters(self):
        self._make_messages()
        url = reverse('messages_inbox')
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('class="msg-filter-btn', html)
        self.assertEqual({c['chat_id'] for c in resp.context['chats']}, {'chat-A', 'chat-B', 'chat-C', 'chat-D'})

        cases = {
            'new': {'chat-A', 'chat-D'},
            'unanswered': {'chat-A', 'chat-C'},
            'unassigned': {'chat-A', 'chat-B'},
            'all': {'chat-A', 'chat-B', 'chat-C', 'chat-D'},
            'unknown': {'chat-A', 'chat-B', 'chat-C', 'chat-D'},
        }
        for key, expected in cases.items():
            resp = self.client.get(url + f'?filter={key}')
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.context['quick_filter'], 'all' if key == 'unknown' else key)
            self.assertEqual({c['chat_id'] for c in resp.context['chats']}, expected)

        # Кнопки фильтра сохраняют остальные GET-параметры
        resp = self.client.get(url + '?filter=new&channel=telegram')
        self.assertEqual(resp.context['filter_urls']['unanswered'], '?filter=unanswered&channel=telegram')

    def test_unassigned_messages_quick_filters(self):
        self._make_messages()
        url = reverse('unassigned_messages')

        resp = self.client.get(url + '?filter=new')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('class="msg-filter-btn', resp.content.decode('utf-8'))
        self.assertEqual(
            {m.external_chat_id for m in resp.context['messages']},
            {'chat-A'},
        )
        # Открытие раздела отметило непрочитанные без сделки как прочитанные
        self.assertFalse(Message.objects.filter(
            direction='in', deal__isnull=True, is_read=False
        ).exists())

        resp = self.client.get(url + '?filter=unanswered')
        self.assertEqual({m.external_chat_id for m in resp.context['messages']}, {'chat-A'})

        resp = self.client.get(url + '?filter=unassigned')
        self.assertEqual({m.external_chat_id for m in resp.context['messages']}, {'chat-A', 'chat-B'})


class AudioTranscriptionTests(TestCase):
    def setUp(self):
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['crm']})
        self.user = User.objects.create_superuser('voice_admin', 'voice@example.com', 'pass')
        self.client.force_login(self.user)
        self.channel = Channel.objects.create(
            name='Wazzup TG', channel_type='telegram',
            wazzup_api_key='key', wazzup_channel_id='waz-chan-1',
        )
        self.msg = Message.objects.create(
            channel=self.channel, direction='in', sender='Иван', recipient='CRM',
            text='[Голосовое сообщение]', external_chat_id='chat-voice',
            attachments=json.dumps([{
                'name': 'voice.ogg',
                'url': 'https://cdn.example.com/voice.ogg',
                'type': 'audio',
            }]),
        )

    def test_transcribe_caches_result_and_returns_it(self):
        url = reverse('transcribe_message', args=[self.msg.id])
        with patch('crm.views._normalize_attachments') as norm, \
             patch('crm.services_transcription.transcribe_audio_url',
                   return_value={'success': True, 'text': 'Документы готовы к отправке'}) as mock_stt:
            norm.return_value = [{
                'name': 'voice.ogg',
                'url': 'https://cdn.example.com/voice.ogg',
                'type': 'audio',
            }]
            resp = self.client.post(url, {'attachment_url': 'https://cdn.example.com/voice.ogg'})
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()['text'], 'Документы готовы к отправке')
            self.assertEqual(mock_stt.call_count, 1)
            self.msg.refresh_from_db()
            self.assertEqual(self.msg.transcription, 'Документы готовы к отправке')
            # Повторный запрос берёт текст из кэша
            resp2 = self.client.post(url)
            self.assertTrue(resp2.json()['cached'])
            self.assertEqual(mock_stt.call_count, 1)

    def test_transcribe_without_audio_returns_400(self):
        self.msg.attachments = json.dumps([{'name': 'doc.pdf', 'url': 'https://cdn.example.com/doc.pdf'}])
        self.msg.save(update_fields=['attachments'])
        resp = self.client.post(reverse('transcribe_message', args=[self.msg.id]))
        self.assertEqual(resp.status_code, 400)

    def test_chat_history_includes_transcription_and_search_finds_it(self):
        self.msg.transcription = 'Нужна квитанция на партию' 
        self.msg.save(update_fields=['transcription'])
        hist = self.client.get(reverse('get_chat_history'), {
            'channel_id': str(self.channel.id),
            'chat_id': 'chat-voice',
        })
        self.assertEqual(hist.status_code, 200)
        self.assertEqual(hist.json()['messages'][0]['transcription'], 'Нужна квитанция на партию')
        search = self.client.get(reverse('get_chat_history'), {
            'channel_id': str(self.channel.id),
            'chat_id': 'chat-voice',
            'q': 'квитанция',
        })
        self.assertEqual(len(search.json()['messages']), 1)


class NoReplyNeededTests(TestCase):
    def setUp(self):
        gs, _ = GlobalSettings.objects.get_or_create(
            id=1, defaults={'modules_enabled': ['crm', 'messaging']}
        )
        gs.modules_enabled = list(set(gs.modules_enabled or []) | {'messaging'})
        gs.save(update_fields=['modules_enabled'])
        self.user = User.objects.create_superuser('noreply_admin', 'noreply@example.com', 'pass')
        self.client.force_login(self.user)
        self.channel = Channel.objects.create(name='Wazzup TG', channel_type='telegram')
        self.msg = Message.objects.create(
            channel=self.channel, direction='in', sender='Клиент', recipient='CRM',
            text='Спасибо, всё понятно', external_chat_id='chat-no-reply',
        )
        self.answered = Message.objects.create(
            channel=self.channel, direction='in', sender='Клиент', recipient='CRM',
            text='Есть ответ', external_chat_id='chat-answered',
        )
        self.out = Message.objects.create(
            channel=self.channel, direction='out', sender='CRM', recipient='Клиент',
            text='Ответ', external_chat_id='chat-answered',
        )

    def test_toggle_excludes_message_from_unanswered_everywhere(self):
        url = reverse('toggle_no_reply_needed', args=[self.msg.id])
        self.assertEqual(self.client.get(url).status_code, 405)

        resp = self.client.post(url)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['status'], 'success')
        self.assertTrue(data['no_reply_needed'])
        self.assertEqual(data['unanswered_count'], 0)

        self.msg.refresh_from_db()
        self.assertTrue(self.msg.no_reply_needed)
        self.assertEqual(message_counts()['unanswered_count'], 0)
        self.assertFalse(unanswered_messages_qs().exists())

        self.assertEqual(
            [c['chat_id'] for c in self.client.get(reverse('messages_inbox') + '?filter=unanswered').context['chats']],
            [],
        )
        self.assertEqual(
            list(self.client.get(reverse('unassigned_messages') + '?filter=unanswered').context['messages']),
            [],
        )

        hist = self.client.get(reverse('get_chat_history'), {
            'channel_id': str(self.channel.id), 'chat_id': 'chat-no-reply',
        })
        self.assertTrue(hist.json()['messages'][0]['no_reply_needed'])
        self.assertFalse(hist.json()['messages'][0]['has_reply'])

        # Повторный нажатие возвращает сообщение в «Ждут ответа»
        resp2 = self.client.post(url)
        self.assertFalse(resp2.json()['no_reply_needed'])
        self.assertEqual(resp2.json()['unanswered_count'], 1)
        self.assertEqual(message_counts()['unanswered_count'], 1)

    def test_button_rendered_and_requires_login(self):
        html = self.client.get(reverse('unassigned_messages')).content.decode('utf-8')
        self.assertIn('toggleNoReplyNeeded', html)
        self.assertIn('Не требует ответа', html)
        self.assertTrue(hasattr(self.msg, 'no_reply_needed'))

        self.client.logout()
        resp = self.client.post(reverse('toggle_no_reply_needed', args=[self.msg.id]))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp['Location'])
