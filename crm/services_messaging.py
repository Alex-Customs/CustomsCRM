import requests
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

def send_telegram_message(channel, chat_id, text):
    """Отправка сообщения в Telegram через бота."""
    if not channel.bot_token:
        return {'success': False, 'error': 'Не задан bot_token'}

    url = f"https://api.telegram.org/bot{channel.bot_token}/sendMessage"
    payload = {'chat_id': chat_id, 'text': text}

    try:
        resp = requests.post(url, json=payload, timeout=10)
        data = resp.json()
        if data.get('ok'):
            return {'success': True, 'message_id': data['result']['message_id']}
        return {'success': False, 'error': data.get('description', 'Ошибка Telegram')}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def send_email_message(channel, to_email, subject, text, attachment=None):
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
    msg.attach(MIMEText(text, 'plain', 'utf-8'))

    # Прикрепляем файл, если он есть
    if attachment:
        part = MIMEBase('application', 'octet-stream')
        part.set_payload(attachment.read())
        encoders.encode_base64(part)
        part.add_header(
            'Content-Disposition',
            f'attachment; filename="{attachment.name}"'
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


def send_wazzup_message(channel, chat_id, text):
    """Отправка сообщения через Wazzup24 (WhatsApp/Telegram/Avito)."""
    if not channel.wazzup_api_key:
        return {'success': False, 'error': 'Не задан API-ключ Wazzup'}
    if not channel.wazzup_channel_id:
        return {'success': False, 'error': 'Не задан ID канала Wazzup'}

    # Определяем chatType по типу канала
    chat_type_map = {
        'whatsapp': 'whatsapp',
        'telegram': 'telegram',
        'avito': 'avito',
    }
    chat_type = chat_type_map.get(channel.channel_type, 'whatsapp')

    url = "https://api.wazzup24.com/v3/message"
    headers = {
        'Authorization': f'Bearer {channel.wazzup_api_key}',
        'Content-Type': 'application/json',
    }
    payload = {
        'channelId': channel.wazzup_channel_id,
        'chatId': chat_id,
        'chatType': chat_type,
        'text': text,
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=15)
        data = resp.json()
        if resp.status_code in (200, 201) and (data.get('messageId') or data.get('key')):
            return {'success': True, 'message_id': data.get('messageId') or data.get('key')}
        return {'success': False, 'error': data.get('error', data.get('message', 'Ошибка Wazzup'))}
    except Exception as e:
        return {'success': False, 'error': str(e)}