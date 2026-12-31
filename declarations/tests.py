"""Тесты XML-экспорта/импорта без обращения к БД."""
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from lxml import etree

from .xml.export import export_declaration, pre_export_check
from .xml.export_extra import export_dts, export_kts
from .xml.imports import _gtd_info, _parse_dt
from .xml.schema import validate


class _QuerySet(list):
    def all(self):
        return self

    def count(self):
        return len(self)

    def order_by(self, *args):
        return self

    def exists(self):
        return bool(self)


def make_declaration():
    item = SimpleNamespace(
        item_number=1,
        description="НАСОСЫ ЦЕНТРОБЕЖНЫЕ",
        tnved_code="8413708100",
        country_origin="DE",
        gross_weight=2545,
        net_weight=2205,
        price=15596953.16,
        customs_value=15909135.25,
        stat_value=211488.46,
        mos_code="1",
        preferences="ОО",
        procedure="10",
        quantity=1,
        unit="шт",
        related_item_id=None,
    )
    return SimpleNamespace(
        declaration_type="ИМ 40 ЭД",
        customs_mode_code="40",
        electronic_sign="ЭД",
        document_id="c5d0ff3b-c5b2-4aaa-9db7-40d86300172d",
        edoc_code="R.036",
        edoc_datetime=None,
        total_customs_value=15909135.25,
        total_goods=1,
        total_places=7,
        invoice_currency="RUB",
        invoice_amount=15596953.16,
        currency_rate=1,
        trade_country="GB",
        deal_character="010",
        delivery_terms="EXW",
        country_origin="DE",
        country_departure="TR",
        country_destination="RU",
        containers="",
        customs_office="10132220",
        goods_location="МОСКВА",
        declarant_info="ООО ТЕПРОТЕК",
        declarant_company=None,
        declarant=None,
        sender=None,
        receiver=None,
        sender_id=None,
        receiver_id=None,
        gtd_number="5101681",
        gtd_date=None,
        customs_code="10132220",
        items=_QuerySet([item]),
        documents=_QuerySet([]),
    )


class XmlExportTests(SimpleTestCase):
    def test_declaration_passes_xsd(self):
        decl = make_declaration()
        self.assertEqual(pre_export_check(decl), [])
        xml = export_declaration(decl)
        ok, errors = validate(xml, "ESADout_CU.xsd")
        self.assertTrue(ok, errors)

    def test_dts_passes_xsd(self):
        xml = export_dts(make_declaration())
        ok, errors = validate(xml, "DTSout_CU.xsd")
        self.assertTrue(ok, errors)

    def test_kts_passes_xsd(self):
        xml = export_kts(make_declaration())
        ok, errors = validate(xml, "KTSout_CU.xsd")
        self.assertTrue(ok, errors)


class XmlImportParseTests(SimpleTestCase):
    @patch("declarations.xml.imports._company", return_value=None)
    def test_parse_exported_dt(self, _mock_company):
        xml = export_declaration(make_declaration())
        root = etree.fromstring(xml)
        with patch("declarations.xml.imports._company", return_value=None):
            data = _parse_dt(root)
        self.assertEqual(data["document_id"], "c5d0ff3b-c5b2-4aaa-9db7-40d86300172d")
        self.assertEqual(data["declaration_type"], "ИМ 40 ЭД")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["tnved_code"], "8413708100")

    def test_gtd_info_from_kts(self):
        root = etree.fromstring(export_kts(make_declaration()))
        info = _gtd_info(root)
        self.assertEqual(info["gtd_number"], "5101681")


class CurrencyRateApiTests(TestCase):
    def setUp(self):
        from core.models import GlobalSettings
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['declarations']})
        self.user = User.objects.create_superuser('rate_admin', 'admin@example.com', 'pass')
        self.client.force_login(self.user)

    def test_rub_rate_is_one(self):
        resp = self.client.get(reverse('api_currency_rate'), {'code': 'RUB'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['rate'], '1.0000')

    @patch('declarations.views.CurrencyRate.get_rate')
    def test_rate_from_db(self, mock_get_rate):
        from decimal import Decimal
        from datetime import date
        mock_get_rate.return_value = SimpleNamespace(
            code='USD', num_code='840', nominal=1, rate=Decimal('96.1234'),
            date=date(2026, 12, 21), source='cbr',
        )
        resp = self.client.get(reverse('api_currency_rate'), {'code': 'usd', 'date': '2026-12-21'})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['rate'], '96.1234')
        self.assertEqual(data['date'], '2026-12-21')
        mock_get_rate.assert_called_once_with('USD', date(2026, 12, 21))


TEMP_ATTACH_ROOT = os.path.join(tempfile.gettempdir(), 'crm_declaration_graph_attachments_test')


class DeclarationGraphModalTests(TestCase):
    def setUp(self):
        from core.models import GlobalSettings
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['declarations']})
        self.user = User.objects.create_superuser('graph_admin', 'admin@example.com', 'pass')
        self.client.force_login(self.user)

    def test_tnved_suggest_by_code_and_description(self):
        from references.models import TNVED
        TNVED.objects.create(code='8413708100', description='насосы центробежные', duty_rate='5.00')
        TNVED.objects.create(code='0101210000', description='лошади чистопородные', duty_rate='0.00')

        resp = self.client.get(reverse('api_tnved'), {'q': '8413'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([r['code'] for r in resp.json()['results']], ['8413708100'])

        resp = self.client.get(reverse('api_tnved'), {'q': 'центробежные'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([r['code'] for r in resp.json()['results']], ['8413708100'])
        self.assertEqual(resp.json()['results'][0]['duty_rate'], '5.00')

        resp = self.client.get(reverse('api_tnved'), {'code': '8413 70 810 0'})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['exact'])

        resp = self.client.get(reverse('api_tnved'), {'code': '9999999999'})
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(resp.json()['success'])

    def test_detail_renders_graph_window(self):
        from .models import Declaration
        decl = Declaration.objects.create(declarant=self.user)
        resp = self.client.get(reverse('declaration_detail', args=[decl.id]))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('id="graph-modal"', html)
        self.assertIn('openGraphModal', html)
        self.assertIn('loadGraphExplanation', html)
        self.assertIn('data-graph-code="14"', html)
        self.assertIn('id="id_currency_rate"', html)
        self.assertIn('id="graph-hint-title"', html)
        self.assertIn('id="graph-explanation-text"', html)
        self.assertIn('changeDeclarationScale', html)
        self.assertNotIn('graph-attach-badge', html)
        self.assertNotIn('dt-attachment-counts', html)

    def test_custom_blank_renders_scale_toolbar(self):
        from core.models import UserProfile
        from .models import Declaration
        profile, _ = UserProfile.objects.get_or_create(user=self.user)
        profile.declaration_layout_preset = 'custom'
        profile.save(update_fields=['declaration_layout_preset'])
        decl = Declaration.objects.create(declarant=self.user)
        resp = self.client.get(reverse('declaration_detail', args=[decl.id]))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('id="dt-scale-toolbar"', html)
        self.assertIn('id="dt-scale-range"', html)
        self.assertIn('id="dt-form-sheet"', html)

    @override_settings(MEDIA_ROOT=TEMP_ATTACH_ROOT)
    def test_graph_attachments_upload_list_and_delete(self):
        import os
        import shutil
        from core.models import UserProfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import Declaration, DeclarationGraphAttachment

        os.makedirs(TEMP_ATTACH_ROOT, exist_ok=True)
        self.addCleanup(lambda: shutil.rmtree(TEMP_ATTACH_ROOT, ignore_errors=True))
        decl = Declaration.objects.create(declarant=self.user)
        url = reverse('declaration_graph_attachments', args=[decl.id, '14'])

        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['items'], [])

        files = [
            SimpleUploadedFile('scan.png', b'\x89PNG\r\n\x1a\n', content_type='image/png'),
            SimpleUploadedFile('contract.pdf', b'%PDF-1.7', content_type='application/pdf'),
        ]
        resp = self.client.post(url, {'files': files})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(len(data['items']), 2)
        self.assertTrue(data['items'][0]['is_image'])
        self.assertFalse(data['items'][1]['is_image'])
        self.assertEqual(data['items'][0]['graph_code'], '14')
        self.assertEqual(DeclarationGraphAttachment.objects.filter(declaration=decl, graph_code='14').count(), 2)

        resp = self.client.get(url)
        self.assertEqual(len(resp.json()['items']), 2)

        att_id = data['items'][0]['id']
        del_url = reverse('declaration_graph_attachment_delete', args=[decl.id, att_id])
        resp = self.client.post(del_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'ok')
        self.assertEqual(DeclarationGraphAttachment.objects.filter(id=att_id).count(), 0)
        self.assertEqual(len(self.client.get(url).json()['items']), 1)

        resp = self.client.post(reverse('declaration_blank_scale_save'), {'scale': '135'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(UserProfile.objects.get(user=self.user).declaration_blank_scale, 135)
        resp = self.client.post(reverse('declaration_blank_scale_save'), {'scale': '0'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(UserProfile.objects.get(user=self.user).declaration_blank_scale, 0)
        resp = self.client.post(reverse('declaration_blank_scale_save'), {'scale': '500'})
        self.assertEqual(resp.status_code, 400)


TEMP_EXPLANATION_ROOT = os.path.join(tempfile.gettempdir(), 'crm_declaration_explanations_test')


class DeclarationGraphExplanationTests(TestCase):
    def setUp(self):
        from core.models import GlobalSettings
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['declarations']})
        self.user = User.objects.create_superuser('expl_admin', 'admin@example.com', 'pass')
        self.client.force_login(self.user)

    def test_settings_page_and_form(self):
        url = reverse('declaration_graph_explanations_settings')
        resp = self.client.get(url, {'graph': '14'})
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('Настройки пояснений к графам ДТ', html)
        self.assertIn('id="expl-file-input"', html)
        self.assertIn('let activeCode = "14";', html)

        resp = self.client.post(url, {
            'action': 'save_text', 'graph_code': '14',
            'title': 'Декларант', 'text': 'Проверить ИНН и ЕГРЮЛ',
        })
        self.assertEqual(resp.status_code, 302)
        from .models import DeclarationGraphExplanation
        expl = DeclarationGraphExplanation.objects.get(graph_code='14')
        self.assertEqual(expl.text, 'Проверить ИНН и ЕГРЮЛ')
        self.assertEqual(expl.updated_by, self.user)

    @override_settings(MEDIA_ROOT=TEMP_EXPLANATION_ROOT)
    def test_explanation_api_text_files_and_delete(self):
        import shutil
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import Declaration, DeclarationGraphAttachment

        os.makedirs(TEMP_EXPLANATION_ROOT, exist_ok=True)
        self.addCleanup(lambda: shutil.rmtree(TEMP_EXPLANATION_ROOT, ignore_errors=True))

        api_url = reverse('declaration_graph_explanation_api', args=['14'])
        resp = self.client.post(api_url, data='{"title": "Декларант", "text": "Строка 1\\nСтрока 2"}',
                                content_type='application/json')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['text'], 'Строка 1\nСтрока 2')
        self.assertEqual(data['attachments'], [])

        files = [
            SimpleUploadedFile('passport.png', b'\x89PNG\r\n\x1a\n', content_type='image/png'),
            SimpleUploadedFile('rules.pdf', b'%PDF-1.7', content_type='application/pdf'),
        ]
        resp = self.client.post(api_url, {'files': files})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(len(data['attachments']), 2)
        self.assertTrue(data['attachments'][0]['is_image'])
        self.assertFalse(data['attachments'][1]['is_image'])
        self.assertEqual(data['text'], 'Строка 1\nСтрока 2')
        self.assertEqual(DeclarationGraphAttachment.objects.filter(
            explanation__graph_code='14', declaration__isnull=True
        ).count(), 2)

        resp = self.client.get(api_url)
        self.assertEqual(len(resp.json()['attachments']), 2)

        # В окне графы вложения показываются в панели пояснения, а не в редакторе графы
        decl = Declaration.objects.create(declarant=self.user)
        detail = self.client.get(reverse('declaration_detail', args=[decl.id]))
        self.assertEqual(detail.status_code, 200)
        html = detail.content.decode('utf-8')
        self.assertIn('id="graph-explanations-settings-link"', html)
        self.assertIn('id="graph-explanation-text"', html)
        self.assertIn('id="graph-hint-title"', html)
        self.assertIn('loadGraphExplanation', html)
        self.assertNotIn('id="graph-attachment-input"', html)
        self.assertNotIn('📎 Вложения графы', html)
        self.assertNotIn('graph-attach-badge', html)
        self.assertNotIn('graph-attach-meta', html)
        self.assertNotIn('item.name', html)
        self.assertNotIn('item.created_at', html)

        att_id = data['attachments'][0]['id']
        del_url = reverse('declaration_graph_explanation_attachment_delete', args=[att_id])
        self.assertEqual(self.client.get(del_url).status_code, 405)
        resp = self.client.post(del_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['graph_code'], '14')
        self.assertEqual(len(self.client.get(api_url).json()['attachments']), 1)

    def test_builtin_hints_migrated_into_explanations(self):
        from .models import DeclarationGraphExplanation

        seeded = DeclarationGraphExplanation.objects.filter(graph_code='1').first()
        self.assertIsNotNone(seeded, 'Миграция 0007 должна перенести встроенную подсказку в пояснения')
        self.assertIn('Тип и признак декларации', seeded.text)

        api_url = reverse('declaration_graph_explanation_api', args=['1'])
        data = self.client.get(api_url).json()
        self.assertEqual(data['title'], 'Декларация')
        self.assertIn('Тип и признак декларации', data['text'])
        self.assertIn('Для электронного декларирования обычно указывается ЭД.', data['text'])

        settings_html = self.client.get(reverse('declaration_graph_explanations_settings'), {'graph': '1'}).content.decode('utf-8')
        self.assertIn('Тип и признак декларации', settings_html)

        # Заполненное пользователем пояснение не затирается встроенным
        seeded.title = 'Своё'
        seeded.text = 'Свой текст'
        seeded.save(update_fields=['title', 'text'])
        self.assertEqual(self.client.get(api_url).json()['text'], 'Свой текст')

        # Встроенные подсказки для граф товара тоже доступны в пояснениях
        self.assertIn('Вес брутто', self.client.get(reverse('declaration_graph_explanation_api', args=['35'])).json()['text'])

