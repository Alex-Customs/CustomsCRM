"""Тесты интеграции с Яндекс.Диском."""
import shutil
import tempfile
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import GlobalSettings, UserProfile
from crm import services_yandex_disk as ydisk
from crm.models import Company, Deal, Document


def _resp(status_code=200, json_data=None, content=b'', text=''):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    resp.content = content
    resp.text = text
    return resp


class YandexDiskServiceTests(TestCase):
    def setUp(self):
        GlobalSettings.objects.get_or_create(id=1, defaults={'modules_enabled': ['crm']})
        self.media_root = tempfile.mkdtemp(prefix='ydisk_test_')
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        self.company = Company.objects.create(name='ООО «Ромашка»', inn='7700000000')
        self.deal = Deal.objects.create(
            company=self.company, title='Партия 1', index='26-DT-101', work_type='DT',
        )
        self.user = User.objects.create_superuser('ydisk_admin', 'admin@example.com', 'pass')
        UserProfile.objects.get_or_create(user=self.user)
        self.client.force_login(self.user)

    def test_paths_and_safe_names(self):
        self.assertEqual(ydisk.safe_name('Инвойс: №1/2*.pdf'), 'Инвойс №12.pdf')
        self.assertEqual(ydisk.client_folder_name(self.company), 'ООО «Ромашка»')
        self.assertEqual(
            ydisk.deal_folder_path(self.deal),
            '/CRM/ООО «Ромашка»/26-DT-101',
        )
        other = Company.objects.create(name='ООО «Ромашка»', inn='7700000001')
        self.assertIn('7700000001', ydisk.client_folder_name(other))
        self.assertEqual(
            ydisk.disk_web_url('/CRM/ООО «Ромашка»/26-DT-101/Инвойс.pdf'),
            'https://disk.yandex.ru/client/disk/CRM/%D0%9E%D0%9E%D0%9E%20%C2%AB%D0%A0%D0%BE%D0%BC%D0%B0%D1%88%D0%BA%D0%B0%C2%BB/26-DT-101/%D0%98%D0%BD%D0%B2%D0%BE%D0%B9%D1%81.pdf',
        )

    @override_settings(YANDEX_DISK_TOKEN='test-oauth-token', YANDEX_DISK_ROOT='CRM')
    def test_oauth_ensure_folder_and_upload(self):
        with patch('crm.services_yandex_disk.requests.request') as req, \
             patch('crm.services_yandex_disk.requests.put') as put, \
             patch.object(ydisk.YandexDiskClient, 'exists', return_value=False):
            req.side_effect = [
                _resp(201),  # PUT /resources — создаём папку
                _resp(200, {'href': 'https://upload.example/href'}),  # GET /resources/upload
            ]
            put.return_value = _resp(201)
            client = ydisk.YandexDiskClient()
            client.ensure_folder('/CRM/Клиент/26-DT-101')
            path = client.upload_bytes('/CRM/Клиент/26-DT-101/Инвойс.pdf', b'pdf-bytes')
            self.assertEqual(path, '/CRM/Клиент/26-DT-101/Инвойс.pdf')
            self.assertEqual(req.call_args_list[0].kwargs['headers']['Authorization'], 'OAuth test-oauth-token')
            self.assertEqual(put.call_args.args[0], 'https://upload.example/href')
            self.assertEqual(put.call_args.kwargs['data'], b'pdf-bytes')
            self.assertNotIn('Authorization', put.call_args.kwargs.get('headers', {}))

    @override_settings(YANDEX_DISK_TOKEN='', YANDEX_DISK_LOGIN='user@example.com',
                       YANDEX_DISK_APP_PASSWORD='app-pass')
    def test_webdav_ensure_folder_upload_download(self):
        with patch('crm.services_yandex_disk.requests.request') as req, \
             patch.object(ydisk.YandexDiskClient, 'exists', return_value=False):
            req.side_effect = [
                _resp(201),  # MKCOL
                _resp(201),  # PUT файла
                _resp(200, content=b'from-disk'),  # GET файла
            ]
            client = ydisk.YandexDiskClient()
            self.assertEqual(client.backend, 'webdav')
            client.ensure_folder('/CRM/Клиент/26-DT-101')
            client.upload_bytes('/CRM/Клиент/26-DT-101/Инвойс.pdf', b'pdf-bytes')
            self.assertEqual(client.download_bytes('/CRM/Клиент/26-DT-101/Инвойс.pdf'), b'from-disk')
            self.assertEqual(req.call_args_list[0].args[0], 'MKCOL')
            self.assertEqual(req.call_args_list[1].kwargs['auth'], ('user@example.com', 'app-pass'))

    def test_upload_view_download_prune_and_delete(self):
        with self.settings(YANDEX_DISK_TOKEN='test-oauth-token', MEDIA_ROOT=self.media_root), \
             patch.object(ydisk.YandexDiskClient, 'exists', return_value=False), \
             patch.object(ydisk.YandexDiskClient, 'ensure_folder') as ensure_folder, \
             patch.object(ydisk.YandexDiskClient, 'upload_bytes', side_effect=lambda path, data, **kw: path) as upload, \
             patch.object(ydisk.YandexDiskClient, 'download_bytes', return_value=b'bytes-from-disk') as download, \
             patch.object(ydisk.YandexDiskClient, 'delete') as delete:
            doc = Document.objects.create(
                deal=self.deal,
                file=SimpleUploadedFile('invoice.pdf', b'local-pdf-bytes', content_type='application/pdf'),
                doc_type='Инвойс',
                uploaded_by=self.user,
            )
            ensure_folder.assert_any_call('/CRM/ООО «Ромашка»/26-DT-101')
            upload.assert_called_once()
            doc.refresh_from_db()
            self.assertEqual(doc.yandex_path, '/CRM/ООО «Ромашка»/26-DT-101/invoice.pdf')
            self.assertIsNotNone(doc.yandex_synced_at)
            self.assertIsNone(doc.yandex_error)

            # Просмотр и скачивание из CRM (локальная копия ещё есть)
            resp = self.client.get(reverse('view_document', args=[doc.id]))
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.content, b'local-pdf-bytes')
            resp = self.client.get(reverse('download_document', args=[doc.id]))
            self.assertEqual(resp['Content-Disposition'][:11], 'attachment;')

            # Через 14 дней локальная копия удаляется, документ отдаётся с Диска
            Document.objects.filter(pk=doc.pk).update(
                local_copy_delete_after=timezone.now() - timedelta(days=1)
            )
            self.assertEqual(ydisk.prune_expired_local_copies(), 1)
            self.assertFalse(ydisk.local_copy_exists(doc))
            resp = self.client.get(reverse('view_document', args=[doc.id]))
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.content, b'bytes-from-disk')
            download.assert_called_with(doc.yandex_path)

            # Удаление документа из CRM удаляет и файл на Диске
            resp = self.client.post(reverse('delete_document', args=[doc.id]))
            self.assertEqual(resp.status_code, 200)
            delete.assert_called_once_with(doc.yandex_path)

    def test_manual_sync_retry(self):
        with self.settings(YANDEX_DISK_TOKEN='test-oauth-token', MEDIA_ROOT=self.media_root), \
             patch.object(ydisk.YandexDiskClient, 'exists', return_value=False), \
             patch.object(ydisk.YandexDiskClient, 'ensure_folder'):
            with patch.object(ydisk.YandexDiskClient, 'upload_bytes', side_effect=RuntimeError('Disk down')):
                doc = Document.objects.create(
                    deal=self.deal,
                    file=SimpleUploadedFile('contract.pdf', b'pdf'),
                    uploaded_by=self.user,
                )
                doc.refresh_from_db()
                self.assertIn('Disk down', doc.yandex_error)

            with patch.object(ydisk.YandexDiskClient, 'upload_bytes', side_effect=lambda path, data, **kw: path):
                resp = self.client.post(reverse('sync_document_to_disk', args=[doc.id]))
                self.assertEqual(resp.status_code, 200, resp.content)
                self.assertEqual(resp.json()['status'], 'success')
                doc.refresh_from_db()
                self.assertIsNone(doc.yandex_error)
                self.assertTrue(doc.yandex_path)

    def test_deal_detail_shows_disk_folder_link(self):
        with self.settings(YANDEX_DISK_TOKEN='test-oauth-token', MEDIA_ROOT=self.media_root), \
             patch.object(ydisk.YandexDiskClient, 'ensure_folder'):
            resp = self.client.get(reverse('deal_detail', args=[self.deal.id]))
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'Папка на Яндекс.Диске')

    def test_disabled_backend_does_not_block_document_save(self):
        with self.settings(YANDEX_DISK_TOKEN='', YANDEX_DISK_LOGIN='', YANDEX_DISK_APP_PASSWORD='',
                           MEDIA_ROOT=self.media_root):
            doc = Document.objects.create(
                deal=self.deal,
                file=SimpleUploadedFile('simple.txt', b'hello'),
                uploaded_by=self.user,
            )
            self.assertIsNone(doc.yandex_path)
            self.assertIsNone(doc.yandex_error)
            resp = self.client.get(reverse('view_document', args=[doc.id]))
            self.assertEqual(resp.content, b'hello')
