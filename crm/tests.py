import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import GlobalSettings, UserProfile
from declarations.models import Declaration, DeclarationItem


class DeclarationBlankModeTests(TestCase):
    def setUp(self):
        GlobalSettings.objects.get_or_create(
            id=1, defaults={'modules_enabled': ['declarations']}
        )
        self.user = User.objects.create_superuser('blank_admin', 'admin@example.com', 'pass')
        self.profile, _ = UserProfile.objects.get_or_create(user=self.user)
        self.client.force_login(self.user)
        self.decl = Declaration.objects.create(
            declarant=self.user, declaration_type='ИМ 40 ЭД', invoice_currency='USD'
        )
        self.item = DeclarationItem.objects.create(
            declaration=self.decl, item_number=1, description='НАСОСЫ', tnved_code='8413708100'
        )

    def test_blank_mode_renders_sheet_and_item_cards(self):
        self.profile.declaration_layout_preset = 'custom'
        self.profile.save()
        resp = self.client.get(reverse('declaration_detail', args=[self.decl.id]))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        # Точный макет печатной ДТ
        self.assertIn('class="blank-sheet dt-form"', html)
        self.assertIn('ДЕКЛАРАЦИЯ НА ТОВАРЫ', html)
        self.assertIn('🖨️ Печать / PDF', html)
        for code in ['1', '2', '10', '13', '14', '22', '23', '27', '28', '49', '52', '53', '54', 'A', 'B', 'C', 'D']:
            self.assertIn(f'data-graph-code="{code}"', html, f'нет графы {code}')
        self.assertIn('id="blank-field-holder"', html)
        self.assertIn('openItemGraphModal', html)
        # Блок товаров по образцу печатной ДТ (31–46), внутри одного листа
        self.assertIn('data-item-graph="31"', html)
        self.assertIn('data-item-graph="44"', html)
        self.assertIn(f'data-item-id="{self.item.id}"', html)
        self.assertIn('data-item-graph="33"', html)
        self.assertIn('8413708100', html)
        self.assertIn('value="custom"', html)
        # Функциональная верхняя панель и окна
        for marker in [
            '?kind=dt', '?kind=dts', '?kind=kts', '?kind=zip',
            'openItemsManagerModal()', 'openCurrencyRatesModal()', 'runDeclarationCheck()',
            'id="items-manager-modal"', 'id="currency-rates-modal"', 'id="declaration-check-modal"',
            'id="dt-items-data"', '/items/reorder/', '/check/',
            '🖨️ Печать / PDF', '📎 Графа 44', '➕ Товар',
        ]:
            self.assertIn(marker, html, f'нет элемента панели: {marker}')

    def test_switch_preset_updates_profile(self):
        resp = self.client.post(
            reverse('declaration_detail', args=[self.decl.id]),
            {'switch_preset': '1', 'preset': 'custom'},
        )
        self.assertEqual(resp.status_code, 302)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.declaration_layout_preset, 'custom')

    def test_item_field_update_single_and_multiple(self):
        url = reverse('api_declaration_item_field', args=[self.decl.id, self.item.id])
        resp = self.client.post(url, {'field': 'gross_weight', 'value': '12.345'})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['success'])
        self.item.refresh_from_db()
        self.assertEqual(str(self.item.gross_weight), '12.345')

        resp = self.client.post(url, {
            'changes': json.dumps({'description': 'НАСОСЫ ЦЕНТРОБЕЖНЫЕ', 'tnved_code': '8413702100'})
        })
        self.assertEqual(resp.status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual(self.item.description, 'НАСОСЫ ЦЕНТРОБЕЖНЫЕ')
        self.assertEqual(self.item.tnved_code, '8413702100')

    def test_item_field_update_rejects_unknown_field_and_bad_value(self):
        url = reverse('api_declaration_item_field', args=[self.decl.id, self.item.id])
        resp = self.client.post(url, {'field': 'is_superuser', 'value': '1'})
        self.assertEqual(resp.status_code, 400)
        resp = self.client.post(url, {'field': 'gross_weight', 'value': 'не число'})
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()['success'])

    def test_items_reorder_and_check_api(self):
        item2 = DeclarationItem.objects.create(
            declaration=self.decl, item_number=2, description='КЛАПАНЫ', tnved_code='8481808100'
        )
        url = reverse('api_declaration_items_reorder', args=[self.decl.id])
        resp = self.client.post(url, {'order': json.dumps([item2.id, self.item.id])})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['success'])
        item2.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(item2.item_number, 1)
        self.assertEqual(self.item.item_number, 2)

        resp = self.client.post(url, {'order': json.dumps([self.item.id])})
        self.assertEqual(resp.status_code, 400)

        check_url = reverse('api_declaration_check', args=[self.decl.id])
        resp = self.client.get(check_url)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('errors', resp.json())
