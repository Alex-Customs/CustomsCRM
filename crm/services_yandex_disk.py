"""Синхронизация документов сделок с Яндекс.Диском.

Структура на Диске: /<YANDEX_DISK_ROOT>/<Клиент>/<Индекс сделки>/<имя файла>

Поддерживаются два способа авторизации (приоритет у OAuth):
  1) YANDEX_DISK_TOKEN — OAuth-токен для REST API Диска;
  2) YANDEX_DISK_LOGIN + YANDEX_DISK_APP_PASSWORD — логин и пароль приложения
     для WebDAV (https://webdav.yandex.ru).

Файл загружается на Диск сразу при добавлении в сделку; локальная копия
в MEDIA_ROOT хранится YANDEX_DISK_LOCAL_TTL_DAYS дней (по умолчанию 14)
для OCR и быстрого доступа, затем удаляется. Просмотр и скачивание из CRM
работают через этот сервис: если локальной копии нет, байты берутся с Диска.
"""
import mimetypes
import os
import re
from datetime import timedelta
from urllib.parse import quote

import requests
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

API_BASE = 'https://cloud-api.yandex.net/v1/disk'
WEBDAV_BASE = 'https://webdav.yandex.ru'
WEB_DISK_BASE = 'https://disk.yandex.ru/client/disk'
MAX_NAME_BYTES = 180
ILLEGAL_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


class YandexDiskError(Exception):
    """Ошибка запроса к Яндекс.Диску."""


def _setting(name, default=''):
    value = getattr(settings, name, None)
    return default if value is None or value == '' else value


def backend():
    if _setting('YANDEX_DISK_TOKEN'):
        return 'oauth'
    if _setting('YANDEX_DISK_LOGIN') and _setting('YANDEX_DISK_APP_PASSWORD'):
        return 'webdav'
    return None


def is_configured():
    return backend() is not None


def _bool_setting(name, default=True):
    raw = getattr(settings, name, None)
    if raw is None or raw == '':
        return default
    if isinstance(raw, bool):
        return raw
    return str(raw).strip().lower() in ('1', 'true', 'yes', 'on')


def local_ttl_days():
    try:
        return max(0, int(_setting('YANDEX_DISK_LOCAL_TTL_DAYS', 14)))
    except (TypeError, ValueError):
        return 14


def safe_name(name, max_bytes=MAX_NAME_BYTES):
    """Привести имя файла/папки к допустимому на Яндекс.Диске виду."""
    text = str(name or '').replace('\r', ' ').replace('\n', ' ')
    text = ILLEGAL_CHARS.sub('', text)
    text = re.sub(r'\s+', ' ', text).strip().strip('.')
    while len(text.encode('utf-8')) > max_bytes and len(text) > 1:
        text = text[:-1].rstrip(' .')
    return text or 'Без названия'


def normalize_path(path):
    parts = [safe_name(p) for p in str(path or '').replace('\\', '/').split('/') if p.strip()]
    return '/' + '/'.join(parts)


def client_folder_name(company):
    """Имя общей папки клиента; при совпадении имён добавляем ИНН или ID."""
    from crm.models import Company

    base = safe_name(company.short_name or company.name)
    others = Company.objects.exclude(pk=company.pk).values_list('name', 'short_name', 'inn')
    if any(safe_name(short or name) == base for name, short, _ in others):
        suffix = f' (ИНН {company.inn})' if company.inn else f' (#{company.pk})'
        base = safe_name(base + suffix)
    return base


def deal_folder_path(deal):
    """Полный путь к папке сделки на Диске."""
    root = normalize_path(_setting('YANDEX_DISK_ROOT', 'CRM'))
    client = client_folder_name(deal.company)
    index = safe_name(deal.index or f'deal-{deal.pk}')
    return normalize_path(f'{root}/{client}/{index}')


def disk_web_url(path):
    """Ссылка на папку/файл в веб-интерфейсе Диска (без публикации файла)."""
    parts = [quote(p, safe='') for p in str(path or '').strip('/').split('/') if p]
    return f'{WEB_DISK_BASE}/' + '/'.join(parts)


class YandexDiskClient:
    def __init__(self, timeout=None):
        self.backend = backend()
        self.token = _setting('YANDEX_DISK_TOKEN')
        self.login = _setting('YANDEX_DISK_LOGIN')
        self.password = _setting('YANDEX_DISK_APP_PASSWORD')
        try:
            self.timeout = int(timeout or _setting('YANDEX_DISK_TIMEOUT', 10))
        except (TypeError, ValueError):
            self.timeout = 10
        if not self.backend:
            raise YandexDiskError('Яндекс.Диск не настроен (YANDEX_DISK_TOKEN или YANDEX_DISK_LOGIN/APP_PASSWORD)')

    def _request(self, method, url, **kwargs):
        kwargs.setdefault('timeout', self.timeout)
        if self.backend == 'oauth':
            headers = dict(kwargs.pop('headers', {}))
            headers['Authorization'] = f'OAuth {self.token}'
            kwargs['headers'] = headers
        else:
            kwargs.setdefault('auth', (self.login, self.password))
        return requests.request(method, url, **kwargs)

    def exists(self, path):
        path = normalize_path(path)
        if self.backend == 'oauth':
            resp = self._request('GET', f'{API_BASE}/resources', params={'path': path})
            if resp.status_code == 200:
                return True
            if resp.status_code == 404:
                return False
            raise YandexDiskError(f'Проверка пути {path}: HTTP {resp.status_code} {resp.text[:300]}')
        resp = self._request('HEAD', WEBDAV_BASE + path)
        if resp.status_code in (200, 204):
            return True
        if resp.status_code == 404:
            return False
        raise YandexDiskError(f'Проверка пути {path}: HTTP {resp.status_code}')

    def ensure_folder(self, path):
        """Создать одну папку; 409/405 означает, что она уже есть."""
        path = normalize_path(path)
        if self.backend == 'oauth':
            resp = self._request('PUT', f'{API_BASE}/resources', params={'path': path})
            if resp.status_code in (200, 201):
                return path
            if resp.status_code == 409 and self.exists(path):
                return path
            raise YandexDiskError(f'Создание папки {path}: HTTP {resp.status_code} {resp.text[:300]}')
        resp = self._request('MKCOL', WEBDAV_BASE + path)
        # 405 — коллекция уже существует; 409 — нет родительской папки
        if resp.status_code in (200, 201, 204, 405):
            return path
        raise YandexDiskError(f'Создание папки {path}: HTTP {resp.status_code} {resp.text[:300]}')

    def upload_bytes(self, path, data, content_type='application/octet-stream', overwrite=False):
        path = normalize_path(path)
        if not overwrite and self.exists(path):
            raise FileExistsError(path)
        if self.backend == 'oauth':
            resp = self._request(
                'GET', f'{API_BASE}/resources/upload',
                params={'path': path, 'overwrite': 'true' if overwrite else 'false'},
            )
            if resp.status_code != 200 or not resp.json().get('href'):
                raise YandexDiskError(f'Получение ссылки загрузки: HTTP {resp.status_code} {resp.text[:300]}')
            href = resp.json()['href']
            # На presigned-ссылку заголовок Authorization передавать нельзя
            put_resp = requests.put(
                href, data=data, timeout=self.timeout,
                headers={'Content-Type': content_type or 'application/octet-stream'},
            )
            if put_resp.status_code not in (200, 201, 204):
                raise YandexDiskError(f'Загрузка файла: HTTP {put_resp.status_code} {put_resp.text[:300]}')
        else:
            resp = self._request(
                'PUT', WEBDAV_BASE + path, data=data,
                headers={'Content-Type': content_type or 'application/octet-stream'},
            )
            if resp.status_code not in (200, 201, 204):
                raise YandexDiskError(f'Загрузка файла: HTTP {resp.status_code} {resp.text[:300]}')
        return path

    def download_bytes(self, path):
        path = normalize_path(path)
        if self.backend == 'oauth':
            resp = self._request('GET', f'{API_BASE}/resources/download', params={'path': path})
            if resp.status_code != 200 or not resp.json().get('href'):
                raise YandexDiskError(f'Получение ссылки скачивания: HTTP {resp.status_code} {resp.text[:300]}')
            href = resp.json()['href']
            file_resp = requests.get(href, timeout=self.timeout)
            if file_resp.status_code not in (200, 204):
                raise YandexDiskError(f'Скачивание файла: HTTP {file_resp.status_code}')
            return file_resp.content
        resp = self._request('GET', WEBDAV_BASE + path)
        if resp.status_code not in (200, 204):
            raise YandexDiskError(f'Скачивание файла: HTTP {resp.status_code}')
        return resp.content

    def delete(self, path):
        path = normalize_path(path)
        if self.backend == 'oauth':
            resp = self._request('DELETE', f'{API_BASE}/resources', params={'path': path, 'permanently': 'true'})
        else:
            resp = self._request('DELETE', WEBDAV_BASE + path)
        if resp.status_code not in (200, 202, 204, 404):
            raise YandexDiskError(f'Удаление файла: HTTP {resp.status_code} {resp.text[:300]}')


def document_filename(doc):
    return safe_name(os.path.basename(doc.file.name or f'Документ {doc.pk}'))


def document_content_type(doc):
    return mimetypes.guess_type(document_filename(doc))[0] or 'application/octet-stream'


def local_copy_exists(doc):
    try:
        return bool(doc.file and doc.file.storage.exists(doc.file.name))
    except Exception:
        return False


def _local_file_bytes(doc):
    if not local_copy_exists(doc):
        return None
    try:
        with doc.file.open('rb') as f:
            return f.read()
    except Exception:
        return None


def read_document_bytes(doc):
    """Байты документа: сначала локальная копия, иначе с Яндекс.Диска."""
    data = _local_file_bytes(doc)
    if data is not None:
        return data
    if doc.yandex_path and is_configured():
        return YandexDiskClient().download_bytes(doc.yandex_path)
    return None


def _unique_remote_path(client, folder, filename):
    base, ext = os.path.splitext(filename)
    candidate = f'{folder}/{filename}'
    n = 2
    while client.exists(candidate):
        candidate = f'{folder}/{base} ({n}){ext}'
        n += 1
    return candidate


def _folder_chain(path):
    parts = [p for p in str(path).strip('/').split('/') if p]
    return ['/' + '/'.join(parts[:i]) for i in range(1, len(parts) + 1)]


def ensure_deal_folder(deal):
    """Создать цепочку /<root>/<Клиент>/<Индекс> на Диске, если её ещё нет."""
    if not is_configured():
        return None
    path = deal_folder_path(deal)
    try:
        # При создании сделки не блокируем CRM долгим ожиданием Диска
        client = YandexDiskClient(timeout=5)
        for folder in _folder_chain(path):
            client.ensure_folder(folder)
        return path
    except Exception:
        # Не ломаем создание сделки, если Диск временно недоступен
        return None


def sync_document(doc, force=False):
    """Загрузить локальный файл документа на Яндекс.Диск."""
    if not is_configured():
        return {'status': 'disabled'}
    if doc.yandex_path and not force and not doc.yandex_error:
        return {'status': 'already', 'path': doc.yandex_path}

    from crm.models import Document

    data = _local_file_bytes(doc)
    if data is None:
        # Например, сгенерированный договор, сохранённый только как путь в БД
        return {'status': 'no_local_file'}

    client = YandexDiskClient()
    try:
        for folder in _folder_chain(deal_folder_path(doc.deal)):
            client.ensure_folder(folder)
        if doc.yandex_path:
            remote = doc.yandex_path
            client.upload_bytes(remote, data, content_type=document_content_type(doc), overwrite=True)
        else:
            remote = _unique_remote_path(client, deal_folder_path(doc.deal), document_filename(doc))
            client.upload_bytes(remote, data, content_type=document_content_type(doc), overwrite=False)
        now = timezone.now()
        Document.objects.filter(pk=doc.pk).update(
            yandex_path=remote,
            yandex_synced_at=now,
            yandex_error=None,
            local_copy_delete_after=now + timedelta(days=local_ttl_days()),
        )
        return {'status': 'uploaded', 'path': remote}
    except Exception as exc:
        msg = f'{type(exc).__name__}: {exc}'[:1000]
        Document.objects.filter(pk=doc.pk).update(yandex_error=msg)
        return {'status': 'error', 'error': msg}


def delete_document_from_disk(doc):
    if not is_configured() or not doc.yandex_path:
        return False
    if not _bool_setting('YANDEX_DISK_DELETE_ON_DOCUMENT_DELETE', True):
        return False
    try:
        YandexDiskClient().delete(doc.yandex_path)
        return True
    except Exception:
        return False


def prune_expired_local_copies(dry_run=False):
    """Удалить локальные копии документов, срок хранения которых истёк."""
    from crm.models import Document

    now = timezone.now()
    cutoff = now - timedelta(days=local_ttl_days())
    qs = Document.objects.exclude(yandex_path='').filter(
        yandex_path__isnull=False,
        yandex_synced_at__isnull=False,
    ).filter(Q(local_copy_delete_after__lte=now) | Q(local_copy_delete_after__isnull=True, yandex_synced_at__lte=cutoff))

    deleted = 0
    for doc in qs.iterator():
        if not local_copy_exists(doc):
            continue
        if not dry_run:
            try:
                doc.file.storage.delete(doc.file.name)
            except Exception:
                continue
        deleted += 1
    return deleted
