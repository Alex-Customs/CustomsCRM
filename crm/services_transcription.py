"""Расшифровка голосовых сообщений через Yandex SpeechKit (STT v1)."""
import json
import os

import requests
from django.conf import settings

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # лимит синхронного распознавания SpeechKit
AUDIO_EXTS = {'mp3', 'ogg', 'oga', 'opus', 'wav', 'webm', 'm4a', 'aac', 'flac', 'mp4'}
CONTENT_TYPES = {
    'ogg': 'audio/ogg', 'oga': 'audio/ogg', 'opus': 'audio/ogg',
    'mp3': 'audio/mpeg', 'wav': 'audio/wav', 'webm': 'audio/webm',
    'm4a': 'audio/mp4', 'mp4': 'audio/mp4', 'aac': 'audio/aac', 'flac': 'audio/flac',
}


def is_audio_attachment(att):
    """Определить, является ли вложение аудио (по имени/типу/URL)."""
    if not isinstance(att, dict):
        return False
    url = (att.get('url') or att.get('contentUri') or att.get('content_uri') or '')
    name = att.get('name') or att.get('filename') or ''
    ext = (name.rsplit('.', 1)[-1] if '.' in name else '').lower()
    att_type = (str(att.get('type') or '') + ' ' + str(att.get('mimeType') or att.get('mime_type') or '')).lower()
    if 'audio' in att_type or 'voice' in att_type:
        return True
    if ext in AUDIO_EXTS:
        return True
    return any(f'.{e}' in url.lower() for e in AUDIO_EXTS)


def find_audio_attachment(attachments, preferred_url=''):
    """Найти аудиовложение в списке нормализованных вложений."""
    if isinstance(attachments, str):
        try:
            attachments = json.loads(attachments)
        except (ValueError, TypeError):
            attachments = []
    if not isinstance(attachments, list):
        return None
    if preferred_url:
        for a in attachments:
            if (a.get('url') or '') == preferred_url:
                return a
    audio = [a for a in attachments if is_audio_attachment(a)]
    return audio[0] if audio else None


def transcribe_audio_url(url, filename=''):
    """Скачать аудио по URL и распознать текст через Yandex SpeechKit.

    Возвращает {'success': bool, 'text': str} или {'success': False, 'error': str}.
    """
    api_key = getattr(settings, 'YANDEX_API_KEY', '') or os.getenv('YANDEX_API_KEY', '')
    folder_id = getattr(settings, 'YANDEX_FOLDER_ID', '') or os.getenv('YANDEX_FOLDER_ID', '')
    if not api_key or not folder_id:
        return {'success': False, 'error': 'Не настроен Yandex SpeechKit (YANDEX_API_KEY / YANDEX_FOLDER_ID)'}
    if not url:
        return {'success': False, 'error': 'Не указана ссылка на аудио'}

    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        return {'success': False, 'error': f'Не удалось скачать аудио: {e}'}

    audio = resp.content
    if not audio:
        return {'success': False, 'error': 'Аудиофайл пуст'}
    if len(audio) > MAX_AUDIO_BYTES:
        return {'success': False, 'error': 'Аудиофайл больше 10 МБ — распознавание недоступно'}

    content_type = (resp.headers.get('Content-Type') or '').split(';')[0].strip().lower()
    ext = (filename.rsplit('.', 1)[-1] if '.' in (filename or '') else '').lower()
    if not content_type or content_type in ('application/octet-stream', 'binary/octet-stream'):
        content_type = CONTENT_TYPES.get(ext, 'audio/ogg')
    if not content_type.startswith('audio/') and content_type != 'video/webm':
        content_type = CONTENT_TYPES.get(ext, 'audio/ogg')

    headers = {
        'Authorization': f'Api-Key {api_key}',
        'Content-Type': content_type,
    }
    params = {
        'lang': getattr(settings, 'SPEECHKIT_LANG', 'ru-RU'),
        'folderId': folder_id,
    }
    try:
        stt = requests.post(
            'https://stt.api.cloud.yandex.net/speech/v1/stt:recognize',
            params=params, headers=headers, data=audio, timeout=60,
        )
        if stt.status_code != 200:
            return {'success': False, 'error': f'SpeechKit HTTP {stt.status_code}: {stt.text[:250]}'}
        text = (stt.json().get('result') or '').strip()
    except Exception as e:
        return {'success': False, 'error': f'Ошибка запроса к SpeechKit: {e}'}

    if not text:
        return {'success': False, 'error': 'Распознавание не вернуло текст (тишина или неподдерживаемый формат)'}
    return {'success': True, 'text': text}
