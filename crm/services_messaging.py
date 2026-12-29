import re
import requests
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from messaging.models import Message
from crm.models import Deal, ContactPerson

WAZZUP_ERROR_MESSAGES = {
    'CHANNEL_MAX_PHONE_NOT_OCCUPIED': 'Канал Max не на связи: телефон не занят / приложение Max не запущено / сессия слетела. Проверьте телефон и канал Max в Wazzup.',
    'WRONG_TRANSPORT': 'Неверный тип канала (chatType не совпадает с каналом). Проверьте, что сообщение отправляется в тот же канал, откуда пришло.',
    'INVALID_MESSAGE_DATA': 'Неверные данные сообщения (chatId / chatType / текст). Проверьте получателя и тип чата.',
    'CHANNEL_NOT_ACTIVE': 'Канал не активен. Проверьте канал в Wazzup.',
    'CHANNEL_DISABLED': 'Канал отключён. Проверьте канал в Wazzup.',
    'PHONE_UNAVAILABLE': 'Телефон недоступен (не в сети / выключен).',
    'QR_IDLE': 'Требуется отсканировать QR-код канала в Wazzup.',
    'UNAUTHORIZED': 'Канал не авторизован. Переподключите канал в Wazzup.',
    'NOT_ENOUGH_MONEY': 'Канал не оплачен (недостаточно средств Wazzup).',
    'OPEN_ELSEWHERE': 'Канал авторизован в другом аккаунте Wazzup.',
}


def wazzup_error_message(code):
    """Переводит код ошибки Wazzup в понятный текст."""
    if not code:
        return 'Ошибка отправки'
    return WAZZUP_ERROR_MESSAGES.get(code, code)


def send_telegram_message(channel, chat_id, text, attachments=None):
    """Отправка сообщения в Telegram через бота (текст и/или файлы)."""
    if not channel.bot_token:
        return {'success': False, 'error': 'Не задан bot_token'}

    files = [f for f in (attachments or []) if f]
    api = f"https://api.telegram.org/bot{channel.bot_token}"

    try:
        if text:
            resp = requests.post(f"{api}/sendMessage", json={'chat_id': chat_id, 'text': text}, timeout=10)
            data = resp.json()
            if not data.get('ok'):
                return {'success': False, 'error': data.get('description', 'Ошибка Telegram')}
            message_id = data['result']['message_id']
        else:
            message_id = None

        errors = []
        for f in files:
            name = getattr(f, 'name', 'file')
            is_image = (getattr(f, 'content_type', '') or '').startswith('image/')
            endpoint = 'sendPhoto' if is_image else 'sendDocument'
            field = 'photo' if is_image else 'document'
            try:
                f.seek(0)
            except (AttributeError, OSError):
                pass
            resp = requests.post(
                f"{api}/{endpoint}",
                data={'chat_id': chat_id},
                files={field: (name, f.read(), getattr(f, 'content_type', None) or 'application/octet-stream')},
                timeout=30,
            )
            data = resp.json()
            if data.get('ok'):
                message_id = message_id or data['result'].get('message_id')
            else:
                errors.append(data.get('description', f'Ошибка отправки {name}'))
        if errors:
            return {'success': False, 'error': '; '.join(errors), 'message_id': message_id}
        return {'success': True, 'message_id': message_id}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def send_email_message(channel, to_email, subject, text, attachment=None, attachments=None):
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    from email.mime.base import MIMEBase
    from email import encoders

    if not all([channel.smtp_server, channel.email_login, channel.email_password]):
        return {'success': False, 'error': 'Не настроен SMTP'}

    msg = MIMEMultipart()
    msg['From'] = channel.email_login
    msg['To'] = to_email
    msg['Subject'] = subject
    msg.attach(MIMEText(text or '', 'plain', 'utf-8'))

    all_files = ([attachment] if attachment else []) + list(attachments or [])
    for f in all_files:
        if not f:
            continue
        part = MIMEBase('application', 'octet-stream')
        part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header(
            'Content-Disposition',
            f'attachment; filename="{getattr(f, "name", "file")}"'
        )
        msg.attach(part)

    try:
        if channel.smtp_port == 465:
            server = smtplib.SMTP_SSL(channel.smtp_server, channel.smtp_port, timeout=10)
        else:
            server = smtplib.SMTP(channel.smtp_server, channel.smtp_port, timeout=10)
            server.starttls()

        server.login(channel.email_login, channel.email_password)
        server.send_message(msg)
        server.quit()
        return {'success': True}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def send_wazzup_message(channel, chat_id, text='', content_uri=None, chat_type=None):
    """Отправка сообщения через Wazzup24 (WhatsApp/Telegram/Avito/Max и группы)."""
    if not channel.wazzup_api_key:
        return {'success': False, 'error': 'Не задан API-ключ Wazzup'}
    if not channel.wazzup_channel_id:
        return {'success': False, 'error': 'Не задан ID канала Wazzup'}

    chat_type = str(chat_type or detect_wazzup_chat_type(channel, chat_id)).strip()

    url = "https://api.wazzup24.com/v3/message"
    headers = {
        'Authorization': f'Bearer {channel.wazzup_api_key}',
        'Content-Type': 'application/json',
    }
    payload = {
        'channelId': channel.wazzup_channel_id,
        'chatId': str(chat_id),
        'chatType': chat_type,
    }
    if content_uri and not text:
        payload['contentUri'] = content_uri
    elif text and not content_uri:
        payload['text'] = text
    elif text and content_uri:
        # Wazzup v3 не принимает text+contentUri вместе; вызывающий код должен слать отдельно.
        return {'success': False, 'error': 'Нужно указать либо text, либо contentUri', 'chatType': chat_type}
    else:
        return {'success': False, 'error': 'Пустое сообщение', 'chatType': chat_type}

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=20)
        data = resp.json() if resp.content else {}
        print(f"[WAZZUP] SEND: chatId={payload['chatId']} chatType={chat_type} status={resp.status_code} resp={str(data)[:500]}")
        if resp.status_code in (200, 201) and (data.get('messageId') or data.get('key')):
            return {
                'success': True,
                'message_id': data.get('messageId') or data.get('key'),
                'chatType': chat_type,
            }
        error = data.get('error') or data.get('message') or f'Ошибка Wazzup ({resp.status_code})'
        description = data.get('description') or ''
        if description and description != error:
            error = f'{error}: {description}'
        return {'success': False, 'error': error, 'chatType': chat_type, 'response': data}
    except Exception as e:
        return {'success': False, 'error': str(e), 'chatType': chat_type}

#====================================
# МОДУЛЬ ПРИВЯЗКИ СДЕЛКИ И СООБЩЕНИЙ
#====================================

# ============================================================
#  ПРИВЯЗКА ВХОДЯЩИХ СООБЩЕНИЙ ПО КОНТАКТАМ КОМПАНИЙ
# ============================================================

def normalize_phone(value):
    """Приводит телефон к последним 10 цифрам для сравнения."""
    digits = re.sub(r'\D', '', value or '')
    return digits[-10:] if len(digits) >= 10 else digits


def find_company_contact(chat_id='', phone='', username='', email='', name=''):
    """
    Ищет контакт в карточке компании клиента по external_chat_id / телефону / username / email / ФИО.
    Возвращает ContactPerson с заполненным company или None.
    """
    qs = ContactPerson.objects.filter(company__isnull=False).select_related('company')
    chat_id = str(chat_id or '').strip()
    norm_chat_digits = re.sub(r'\D', '', chat_id)

    if chat_id:
        exact = qs.filter(external_chat_id=chat_id).first()
        if exact:
            return exact
        # Wazzup часто отдаёт chatId вида '79161234567@c.us'
        if norm_chat_digits and not chat_id.startswith('-') and len(norm_chat_digits) <= 12:
            norm = normalize_phone(norm_chat_digits)
            for c in qs.exclude(external_chat_id__isnull=True).exclude(external_chat_id=''):
                if normalize_phone(c.external_chat_id) == norm:
                    return c

    norm_phone = normalize_phone(phone)
    if norm_phone:
        for c in qs.exclude(phone__isnull=True).exclude(phone=''):
            if normalize_phone(c.phone) == norm_phone:
                return c

    if username:
        uname = username.strip().lstrip('@').lower()
        for c in qs.exclude(external_chat_id__isnull=True).exclude(external_chat_id=''):
            if c.external_chat_id.strip().lstrip('@').lower() == uname:
                return c

    if email:
        found = qs.filter(email__iexact=email.strip()).first()
        if found:
            return found

    if name:
        found = qs.filter(full_name__iexact=name.strip()).first()
        if found:
            return found

    return None


def get_open_deals_for_contact(contact):
    """Все открытые сделки компании контакта."""
    if not contact or not contact.company_id:
        return []
    return list(Deal.objects.filter(company_id=contact.company_id, closing_status='open').order_by('-created_at'))


def create_inbound_messages(
    channel, *, text, sender, recipient='CRM',
    chat_id='', message_id='', chat_type='',
    contact=None, company=None, contact_data=None, attachments=None,
    direction='in',
):
    """
    Сохраняет сообщение Wazzup.

    direction='in' — по одной копии на каждую открытую сделку компании контакта;
                     если открытых сделок нет — в «Неразобранных».
    direction='out' (эхо ответов из других мессенджеров/приложений) — одна запись
                     на чат, чтобы не дублировать сообщение в переписке.

    Возвращает список созданных/обновлённых Message.
    """
    contact_data = contact_data or {}
    if direction == 'out' and contact and contact.company_id:
        found = contact
        company = contact.company
    else:
        found = find_company_contact(
            chat_id=chat_id,
            phone=contact_data.get('phone') or (contact.phone if contact else ''),
            username=contact_data.get('username') or '',
            email=contact_data.get('email') or (contact.email if contact else ''),
            name=contact_data.get('name') or ((contact.full_name if contact else '') if direction == 'in' else ''),
        )
        if found:
            contact = found
            company = found.company

    if not company and contact and contact.company_id:
        company = contact.company

    ext_id = str(message_id) if message_id else None

    if direction == 'out':
        from django.utils import timezone

        qs = Message.objects.filter(
            channel=channel, direction='out', external_chat_id=chat_id or None,
        )
        existing = None
        if ext_id:
            existing = qs.filter(external_id=ext_id).first()
        if not existing:
            # Wazzup иногда присылает другой messageId в эхо, чем вернул API отправки
            existing = qs.filter(
                text=text, created_at__gte=timezone.now() - timezone.timedelta(minutes=5),
            ).first()

        deal = resolve_deal_for_message(channel, chat_id, contact=contact)
        if existing:
            update_fields = []
            for field, value in (
                ('external_id', ext_id),
                ('chat_type', chat_type or None),
                ('contact', contact),
                ('company', company),
                ('deal', deal),
                ('attachments', attachments),
            ):
                if value and not getattr(existing, field):
                    setattr(existing, field, value)
                    update_fields.append(field)
            if update_fields:
                existing.save(update_fields=update_fields)
            result = [existing]
        else:
            result = [Message.objects.create(
                channel=channel,
                direction='out',
                is_read=True,
                external_id=ext_id,
                external_chat_id=chat_id or None,
                chat_type=chat_type or None,
                sender=sender,
                recipient=chat_id or recipient,
                text=text,
                contact=contact,
                company=company,
                deal=deal,
                attachments=attachments,
            )]

        # Ответ дан в другом мессенджере => входящие этого чата уже просмотрены
        if chat_id:
            Message.objects.filter(
                channel=channel, external_chat_id=chat_id, direction='in', is_read=False,
            ).update(is_read=True)
        return result

    deals = get_open_deals_for_contact(contact)
    targets = deals or [None]

    created = []
    for deal in targets:
        existing = Message.objects.filter(
            channel=channel, direction='in', deal=deal,
            external_chat_id=chat_id or None,
        )
        if ext_id:
            existing = existing.filter(external_id=ext_id)
        else:
            existing = existing.filter(text=text, sender=sender)
        if existing.exists():
            continue
        created.append(Message.objects.create(
            channel=channel,
            direction='in',
            external_id=ext_id,
            external_chat_id=chat_id or None,
            chat_type=chat_type or None,
            sender=sender,
            recipient=recipient,
            text=text,
            contact=contact,
            company=company,
            deal=deal,
            attachments=attachments,
        ))
    return created


def detect_wazzup_chat_type(channel, chat_id='', text=None):
    """
    Return chatType for Wazzup v3 send.
    Priority: exact chatType from latest message for this chat (critical for Telegram groups),
    then fallback by channel type / chatId shape.
    """
    chat_type_map = {
        'whatsapp': 'whatsapp',
        'telegram': 'telegram',
        'avito': 'avito',
        'max': 'max',
        'maxgroup': 'maxgroup',
    }
    chat_id = str(chat_id or '').strip()
    if chat_id:
        last_in = Message.objects.filter(
            channel=channel, external_chat_id=chat_id, direction='in',
        ).exclude(chat_type__isnull=True).exclude(chat_type='').order_by('-id').first()
        if last_in and last_in.chat_type:
            return last_in.chat_type
        last_any = Message.objects.filter(
            channel=channel, external_chat_id=chat_id,
        ).exclude(chat_type__isnull=True).exclude(chat_type='').order_by('-id').first()
        if last_any and last_any.chat_type:
            return last_any.chat_type
    # Safety net for Telegram groups: group chat IDs are negative.
    if channel.channel_type == 'telegram' and chat_id.startswith('-'):
        return 'telegroup'
    return chat_type_map.get(channel.channel_type, 'whatsapp')


def resolve_deal_for_message(channel, chat_id, contact=None):
    """
    Определяет сделку для нового сообщения из чата (channel + chat_id).
    Возвращает Deal или None.
    """
    if not chat_id:
        return None

    # 1. Последнее сообщение этого чата, уже привязанное к сделке
    last = (
        Message.objects
        .filter(channel=channel, external_chat_id=chat_id, deal__isnull=False)
        .select_related('deal')
        .order_by('-created_at')
        .first()
    )
    if last and last.deal and last.deal.closing_status == 'open':
        return last.deal

    # 2. Если у компании/контакта ровно одна активная сделка
    company = contact.company if contact else None
    if not company:
        found = find_company_contact(
            chat_id=chat_id,
            phone=contact.phone if contact else '',
            email=contact.email if contact else '',
        )
        company = found.company if found else None
    if company:
        active = Deal.objects.filter(company=company, closing_status='open')
        if active.count() == 1:
            return active.first()

    # 3. Ничего не нашли — оставляем в «Неразобранных»
    return None