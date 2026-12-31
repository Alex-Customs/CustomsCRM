"""Тесты раздела «Мои работы»: поиск, фильтры, периоды и экспорт в Excel."""
import os
import shutil
import tempfile
from datetime import date, datetime
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from core.models import GlobalSettings
from declarations.models import Declaration
from .models import Company, Deal, Document

MEDIA_ROOT = os.path.join(tempfile.gettempdir(), 'crm_my_works_test')
TODAY = date(2026, 12, 31)


class MyWorksTests(TestCase):
    def setUp(self):
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['crm', 'declarations']})
        os.makedirs(MEDIA_ROOT, exist_ok=True)
        self.addCleanup(shutil.rmtree, MEDIA_ROOT, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=MEDIA_ROOT)
        override.enable()
        self.addCleanup(override.disable)

        self.user = User.objects.create_user('worker', 'worker@example.com', 'pass')
        self.other = User.objects.create_user('other', 'other@example.com', 'pass')
        self.client.force_login(self.user)

        self.company = Company.objects.create(name='ООО «Ромашка»', inn='7700000001')
        self.company2 = Company.objects.create(name='ООО «Василёк»', inn='7700000002')

        self.deal_current = Deal.objects.create(
            company=self.company, title='Импорт насосов, особая партия',
            index='26-DT-101', work_type='DT', responsible=self.user,
            amount=150000.50, is_paid=True, closing_status='won', result_code='10',
            notes='Пояснение к сделке про поставку',
        )
        self.deal_prev = Deal.objects.create(
            company=self.company2, title='Сертификация оборудования',
            index='26-SERT-202', work_type='SERT', responsible=self.user,
            amount=85000, is_paid=False, closing_status='open',
        )
        self.deal_old = Deal.objects.create(
            company=self.company, title='Юридическая работа по контракту',
            index='25-UR-303', work_type='UR', responsible=self.user,
            amount=42000, is_paid=True, closing_status='lost',
        )
        self.deal_foreign = Deal.objects.create(
            company=self.company2, title='Чужая сделка',
            index='26-DT-404', work_type='DT', responsible=self.other,
            amount=999999,
        )

        # Привязываем даты создания вручную (auto_now_add)
        Deal.objects.filter(pk=self.deal_current.pk).update(
            created_at=timezone.make_aware(datetime(2026, 12, 15, 10, 0)))
        Deal.objects.filter(pk=self.deal_prev.pk).update(
            created_at=timezone.make_aware(datetime(2026, 11, 20, 10, 0)))
        Deal.objects.filter(pk=self.deal_old.pk).update(
            created_at=timezone.make_aware(datetime(2025, 5, 10, 10, 0)))
        Deal.objects.filter(pk=self.deal_foreign.pk).update(
            created_at=timezone.make_aware(datetime(2026, 12, 18, 10, 0)))

        self.decl = Declaration.objects.create(
            deal=self.deal_current, index='26-DT-101-ДТ', gtd_number='5101681',
            declaration_type='ИМ 40 ЭД',
        )
        self.doc = Document.objects.create(
            deal=self.deal_prev, doc_type='Сертификат',
            file=SimpleUploadedFile('сертификат_123.pdf', b'%PDF-1.7'),
            uploaded_by=self.user,
        )

    def _get(self, **params):
        base = {'tab': 'works'}
        base.update(params)
        with patch('crm.services_my_works.timezone.localdate', return_value=TODAY):
            return self.client.get(reverse('my_salary'), base)

    def test_search_covers_declarations_clients_descriptions_documents_and_indices(self):
        cases = {
            '26-DT-101-ДТ': self.deal_current,   # индекс декларации
            '5101681': self.deal_current,        # номер ДТ
            'ИМ 40 ЭД': self.deal_current,       # тип декларации
            'Ромашка': self.deal_current,        # клиент
            'Василёк': self.deal_prev,           # клиент
            'особая партия': self.deal_current,  # описание сделки
            'Пояснение к сделке': self.deal_current,  # заметки сделки
            'сертификат_123': self.deal_prev,    # документ к сделке
            'Сертификат': self.deal_prev,        # тип документа
            '26-SERT-202': self.deal_prev,       # индекс сделки
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                resp = self._get(q=query)
                self.assertEqual(resp.status_code, 200)
                ids = [d.id for d in resp.context['works_page']]
                self.assertIn(expected.id, ids)
                self.assertNotIn(self.deal_foreign.id, ids)

        # Несколько слов = пересечение условий
        resp = self._get(q='Ромашка насосов')
        self.assertEqual([d.id for d in resp.context['works_page']], [self.deal_current.id])

        # Итоговая сумма не искажается из-за join'ов
        self.assertEqual(resp.context['works_count'], 1)
        self.assertEqual(resp.context['works_total'], self.deal_current.amount)

    def test_field_filters(self):
        resp = self._get(work_type='DT')
        self.assertEqual([d.id for d in resp.context['works_page']], [self.deal_current.id])

        resp = self._get(closing_status='won', is_paid='1')
        self.assertEqual([d.id for d in resp.context['works_page']], [self.deal_current.id])

        resp = self._get(is_paid='0')
        self.assertEqual([d.id for d in resp.context['works_page']], [self.deal_prev.id])

        resp = self._get(company_id=str(self.company2.id), amount_from='50000')
        self.assertEqual([d.id for d in resp.context['works_page']], [self.deal_prev.id])

        resp = self._get(result_code='10')
        self.assertEqual([d.id for d in resp.context['works_page']], [self.deal_current.id])

    def test_period_filters(self):
        resp = self._get(period='current_month')
        self.assertIn(self.deal_current.id, [d.id for d in resp.context['works_page']])
        self.assertNotIn(self.deal_prev.id, [d.id for d in resp.context['works_page']])

        resp = self._get(period='previous_month')
        self.assertEqual([d.id for d in resp.context['works_page']], [self.deal_prev.id])

        resp = self._get(period='current_year')
        ids = [d.id for d in resp.context['works_page']]
        self.assertEqual(set(ids), {self.deal_current.id, self.deal_prev.id})

        resp = self._get(period='custom', date_from='2025-01-01', date_to='2025-12-31')
        self.assertEqual([d.id for d in resp.context['works_page']], [self.deal_old.id])

        resp = self._get()
        self.assertEqual(resp.context['works_count'], 3)

    def test_excel_export_respects_period_and_filters(self):
        resp = self._get(period='current_month', export='excel')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            resp['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        self.assertIn('my_works_current_month.xlsx', resp['Content-Disposition'])

        wb = load_workbook(BytesIO(resp.content))
        ws = wb.active
        rows = list(ws.values)
        self.assertEqual(rows[0], ('Индекс', 'Декларация или документ', 'Клиент', 'Стоимость'))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], '26-DT-101')
        self.assertIn('26-DT-101-ДТ', rows[1][1])
        self.assertIn('5101681', rows[1][1])
        self.assertEqual(rows[1][2], 'ООО «Ромашка»')
        self.assertEqual(rows[1][3], 150000.50)

        # Заданный период + фильтр по типу работы
        resp = self._get(period='custom', date_from='2026-11-01', date_to='2026-11-30',
                         work_type='SERT', export='excel')
        rows = list(load_workbook(BytesIO(resp.content)).active.values)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], '26-SERT-202')
        self.assertIn('сертификат_123.pdf', rows[1][1])
        self.assertEqual(rows[1][3], 85000)

        # Экспорт без периода отдаёт все сделки пользователя
        resp = self._get(export='excel')
        rows = list(load_workbook(BytesIO(resp.content)).active.values)
        self.assertEqual(len(rows), 4)

    def test_export_url_preserves_active_filters(self):
        resp = self._get(period='previous_month', work_type='SERT')
        url = resp.context['works_export_url']
        self.assertIn('tab=works', url)
        self.assertIn('export=excel', url)
        self.assertIn('period=previous_month', url)
        self.assertIn('work_type=SERT', url)
        self.assertEqual(url.count('export='), 1)
