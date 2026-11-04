from messaging.models import InternalMessage

def unread_messages(request):
    if request.user.is_authenticated:
        # Считаем все непрочитанные сообщения, где пользователь не отправитель
        count = InternalMessage.objects.filter(is_read=False).exclude(sender=request.user).count()
        return {'unread_chat_count': count}
    return {'unread_chat_count': 0}