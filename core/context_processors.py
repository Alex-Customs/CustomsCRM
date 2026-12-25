from django.db.models import OuterRef, Exists
from messaging.models import InternalMessage, Message
from .models import GlobalSettings

def unread_messages(request):
    if request.user.is_authenticated:
        # Считаем все непрочитанные внутренние сообщения, где пользователь не отправитель
        count = InternalMessage.objects.filter(is_read=False).exclude(sender=request.user).count()
        incoming_qs = Message.objects.filter(direction='in', is_rejected=False)
        incoming_new_count = incoming_qs.filter(is_read=False).count()
        # "Неотвеченные": входящие, по которым ещё не было исходящего в тот же чат
        last_out = Message.objects.filter(
            channel_id=OuterRef('channel_id'),
            external_chat_id=OuterRef('external_chat_id'),
            direction='out',
            id__gt=OuterRef('pk'),
        )
        unanswered_count = incoming_qs.annotate(
            has_reply=Exists(last_out)
        ).filter(has_reply=False).count()
        latest_id = incoming_qs.order_by('-id').values_list('id', flat=True).first() or 0
        return {
            'unread_chat_count': count,
            'incoming_new_count': incoming_new_count,
            'unanswered_count': unanswered_count,
            'latest_incoming_id': latest_id,
        }
    return {'unread_chat_count': 0, 'incoming_new_count': 0, 'unanswered_count': 0, 'latest_incoming_id': 0}

def global_settings(request):
    try:
        settings_obj = GlobalSettings.objects.first()
    except Exception:
        settings_obj = None
    
    if not settings_obj:
        enabled = []
    else:
        enabled = settings_obj.modules_enabled or []

    # Выключатель модулей
    return {
        'enabled_modules': enabled,
        'is_declarations_enabled': 'declarations' in enabled,
        'is_chats_enabled': 'chats' in enabled,
        'is_references_enabled': 'references' in enabled,
        'is_quizzes_enabled': 'quizzes' in enabled,
        'is_messaging_enabled': 'messaging' in enabled,
        'is_hr_enabled': 'hr' in enabled,
        'is_calculator_enabled': 'calculator' in enabled,
    }