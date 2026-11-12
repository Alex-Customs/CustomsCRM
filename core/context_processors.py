from messaging.models import InternalMessage
from .models import GlobalSettings

def unread_messages(request):
    if request.user.is_authenticated:
        # Считаем все непрочитанные сообщения, где пользователь не отправитель
        count = InternalMessage.objects.filter(is_read=False).exclude(sender=request.user).count()
        return {'unread_chat_count': count}
    return {'unread_chat_count': 0}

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