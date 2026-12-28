import json
import tempfile
from datetime import date

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .indexing import rebuild_search_vectors
from .models import (
    DocumentFragment, DocumentVersion, LegalDocument, LegalNote, TradeMeasure,
)
from .search import (
    get_versions_diff, parse_query, search_legal, search_measures,
)


class LegalSearchTests(TestCase):
    def setUp(self):
        self.doc = LegalDocument.objects.create(
            doc_type=LegalDocument.DocType.GOV_DECREE,
            issuer='Правительство РФ', number='353',
            date_signed=date(2020, 3, 12),
            title='Об особенностях разрешительной деятельности',
            status=LegalDocument.Status.ACTIVE,
        )
        self.v1 = DocumentVersion.objects.create(
            document=self.doc, version_no=1, valid_from=date(2020, 3, 20),
            valid_to=date(2026, 5, 1), is_current=False,
        )
        self.v2 = DocumentVersion.objects.create(
            document=self.doc, version_no=2, valid_from=date(2026, 5, 1),
            is_current=True,
        )
        self.f_old = DocumentFragment.objects.create(
            version=self.v1, level='paragraph', number='12', path='п.12',
            sort_order=12, text='Требуется сертификат соответствия на насосы.',
            text_plain='Требуется сертификат соответствия на насосы.',
        )
        self.f_new = DocumentFragment.objects.create(
            version=self.v2, level='paragraph', number='12', path='п.12',
            sort_order=12, text='Сертификат соответствия не требуется в отношении насосов.',
            text_plain='Сертификат соответствия не требуется в отношении насосов.',
        )
        rebuild_search_vectors()

    def test_query_parsing(self):
        p = parse_query('п. 12 ПП РФ 353 на 01.03.2026')
        self.assertEqual(p.paragraph, '12')
        self.assertEqual(p.number, '353')
        self.assertEqual(p.date_on, date(2026, 3, 1))

        p = parse_query('сертификат на насос 8413708100 из Китая')
        self.assertEqual(p.hs_code, '8413708100')
        self.assertEqual(p.intent, 'measure_lookup')

    def test_version_valid_on_date(self):
        old = search_legal('сертификат насосы', on_date=date(2025, 1, 1), limit=10)
        self.assertEqual([r['fragment']['id'] for r in old['results']], [self.f_old.pk])

        new = search_legal('сертификат насосы', on_date=date(2026, 6, 1), limit=10)
        self.assertEqual([r['fragment']['id'] for r in new['results']], [self.f_new.pk])

    def test_exact_requisites_search(self):
        res = search_legal('п. 12 ПП РФ 353', limit=10)
        self.assertIn(self.f_new.pk, [r['fragment']['id'] for r in res['results']])
        self.assertIn('exact', res['results'][0]['why'])

    def test_history_flag(self):
        res = search_legal('сертификат насосы', on_date=date(2025, 1, 1),
                           include_history=True, limit=10)
        self.assertEqual(len(res['results']), 2)

    def test_diff(self):
        diff = get_versions_diff(self.doc.pk, self.v1.pk, self.v2.pk)
        self.assertEqual(diff['count'], 1)
        self.assertEqual(diff['changes'][0]['change'], 'modified')
        self.assertIn('не требуется', diff['changes'][0]['after'])


class LegalMeasuresTests(TestCase):
    def setUp(self):
        self.doc = LegalDocument.objects.create(
            doc_type=LegalDocument.DocType.TECH_REG,
            issuer='ЕАЭС', number='010/2011', title='О безопасности машин и оборудования',
        )
        self.measure = TradeMeasure.objects.create(
            measure_type='cert', hs_from='8413700000', hs_to='8413709999',
            country_code='', direction=TradeMeasure.Direction.IMPORT,
            legal_basis=self.doc, required_doc='Сертификат ТР ТС 010/2011',
            valid_from=date(2020, 1, 1),
        )

    def test_measure_lookup(self):
        res = search_measures(hs_code='8413708100', country_code='CN')
        self.assertEqual(res['count'], 1)
        self.assertEqual(res['results'][0]['id'], self.measure.pk)

        miss = search_measures(hs_code='8703239000', country_code='CN')
        self.assertEqual(miss['count'], 0)

    def test_measure_validity_dates(self):
        res = search_measures(hs_code='8413708100', on_date=date(2019, 1, 1))
        self.assertEqual(res['count'], 0)


class LegalApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='lawyer', password='pass12345')
        self.client.force_login(self.user)
        self.doc = LegalDocument.objects.create(
            doc_type=LegalDocument.DocType.LAW, issuer='Госдума', number='311-ФЗ',
            title='О таможенном регулировании',
        )
        self.v = DocumentVersion.objects.create(
            document=self.doc, version_no=1, valid_from=date(2020, 1, 1), is_current=True,
        )
        self.frag = DocumentFragment.objects.create(
            version=self.v, level='article', number='34', path='Ст.34',
            text='Таможенная декларация подается при перемещении товаров.',
            text_plain='Таможенная декларация подается при перемещении товаров.',
        )
        rebuild_search_vectors()

    def test_api_search_and_document(self):
        r = self.client.get(reverse('legal:api_legal_search'), {'q': 'ст. 34 311-ФЗ'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['count'] > 0)

        r = self.client.get(reverse('legal:api_legal_document', args=[self.doc.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()['fragments_on_date']), 1)

    def test_api_search_requires_auth(self):
        self.client.logout()
        r = self.client.get(reverse('legal:api_legal_search'), {'q': '311-ФЗ'})
        self.assertEqual(r.status_code, 302)

    def test_api_notes(self):
        r = self.client.post(reverse('legal:api_legal_notes'), {
            'document': self.doc.pk, 'fragment': self.frag.pk,
            'note_type': LegalNote.NoteType.COMMENT, 'body': 'Проверить редакцию',
        })
        self.assertEqual(r.status_code, 201)
        self.assertEqual(LegalNote.objects.count(), 1)

    def test_import_command(self):
        payload = {
            'document': {
                'doc_type': 'gov_decree', 'issuer': 'Правительство РФ',
                'number': '999', 'date_signed': '2026-01-10',
                'title': 'Тестовый акт', 'status': 'active',
            },
            'version': {'version_no': 1, 'valid_from': '2026-01-15', 'is_current': True},
            'fragments': [
                {'id': 'p1', 'level': 'paragraph', 'number': '1', 'path': 'п.1',
                 'text': 'Разрешен ввоз товаров без ограничений.'},
            ],
        }
        with tempfile.NamedTemporaryFile('w', suffix='.json', encoding='utf-8', delete=False) as fh:
            json.dump(payload, fh, ensure_ascii=False)
            path = fh.name
        call_command('import_legal_json', path)
        imported = LegalDocument.objects.get(number='999')
        self.assertEqual(imported.versions.count(), 1)
        self.assertEqual(imported.versions.first().fragments.count(), 1)
        res = search_legal('разрешен ввоз товаров', limit=10)
        self.assertTrue(any(r['document']['id'] == imported.pk for r in res['results']))
