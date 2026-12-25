from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.urls import reverse
from django.contrib import messages as flash_messages
from django.db.models import Exists, OuterRef
from .models import InternalChat, InternalMessage, Message
from django.http import JsonResponse
from core.decorators import module_required

@login_required
@module_required('chats', "Внутренний чат отключён.")
def internal_chats(request):
    general_chat, _ = InternalChat.objects.get_or_create(chat_type='general')
    my_chats = InternalChat.objects.filter(chat_type='direct', participants=request.user)
    users = User.objects.exclude(id=request.user.id).filter(is_active=True)
    
    chat_id = request.GET.get('chat')
    active_chat = None
    messages_list = []
    
    if chat_id:
        active_chat = get_object_or_404(InternalChat, id=chat_id)
        if active_chat.chat_type == 'direct' and request.user not in active_chat.participants.all():
            return redirect('internal_chats')
        messages_list = active_chat.messages.all().select_related('sender')
        # Отмечаем как прочитанные
        active_chat.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)
    elif general_chat:
        active_chat = general_chat
        messages_list = general_chat.messages.all().select_related('sender')
    
    # --- НОВЫЙ БЛОК: Получаем ID чатов с непрочитанными сообщениями ---
    unread_chat_ids = list(InternalMessage.objects.filter(
        is_read=False
    ).exclude(sender=request.user).values_list('chat_id', flat=True).distinct())
    # -----------------------------------------------------------------

    return render(request, 'crm/internal_chats.html', {
        'general_chat': general_chat,
        'my_chats': my_chats,
        'users': users,
        'active_chat': active_chat,
        'messages_list': messages_list,
        'unread_chat_ids': unread_chat_ids, # <--- Передаем в шаблон
    })

@login_required
def start_direct_chat(request, user_id):
    other_user = get_object_or_404(User, id=user_id)
    chat = InternalChat.objects.filter(chat_type='direct', participants=request.user).filter(participants=other_user).first()
    
    if not chat:
        chat = InternalChat.objects.create(chat_type='direct')
        chat.participants.add(request.user, other_user)
        
    return redirect(f"{reverse('internal_chats')}?chat={chat.id}")

@login_required
def send_internal_message(request, chat_id):
    if request.method == 'POST':
        chat = get_object_or_404(InternalChat, id=chat_id)
        text = request.POST.get('text', '').strip()
        if text:
            InternalMessage.objects.create(chat=chat, sender=request.user, text=text)
        return redirect(f"{reverse('internal_chats')}?chat={chat.id}")
    return redirect('internal_chats')

@login_required
def mark_chat_read(request, chat_id):
    if request.method == 'POST':
        chat = get_object_or_404(InternalChat, id=chat_id)
        # Помечаем все сообщения в чате (кроме своих) как прочитанные
        chat.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)
        return JsonResponse({'status': 'success'})
    return JsonResponse({'status': 'error'}, status=400)

#=============================================================================
# АВТОМАТИЧЕСКАЯ ПРОВЕРКА НАЛИЧИЯ СООБЩЕНИЙ
#=============================================================================

@login_required
def get_new_messages(request, chat_id):
    chat = get_object_or_404(InternalChat, id=chat_id)
    
    # Проверка прав
    if chat.chat_type == 'direct' and request.user not in chat.participants.all():
        return JsonResponse({'status': 'error'}, status=403)
        
    # Берем последние 50 сообщений
    messages = chat.messages.all().select_related('sender').order_by('-created_at')[:50]
    messages = reversed(messages) # Разворачиваем в хронологический порядок
    
    data = []
    for msg in messages:
        data.append({
            'id': msg.id,
            'sender': msg.sender.get_full_name() or msg.sender.username,
            'sender_id': msg.sender.id,
            'text': msg.text,
            'created_at': msg.created_at.strftime('%H:%M'),
            'is_own': msg.sender == request.user,
        })
        
    # Отмечаем сообщения как прочитанные
    chat.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)
    
    return JsonResponse({'status': 'success', 'messages': data})

#=============================================================================
# ЧАТ УДАЛИТЬ СООБЩЕНИЯ
#=============================================================================


@login_required
def get_unread_count(request):
    count = InternalMessage.objects.filter(
        is_read=False
    ).exclude(sender=request.user).count()

    incoming_qs = Message.objects.filter(direction='in', is_rejected=False)
    incoming_new_count = incoming_qs.filter(is_read=False).count()
    from django.db.models import Exists, OuterRef
    last_out = Message.objects.filter(
        channel_id=OuterRef('channel_id'),
        external_chat_id=OuterRef('external_chat_id'),
        direction='out',
        id__gt=OuterRef('pk'),
    )
    unanswered_count = incoming_qs.annotate(has_reply=Exists(last_out)).filter(has_reply=False).count()
    unassigned_count = incoming_qs.filter(deal__isnull=True).count()

    latest = incoming_qs.order_by('-id').values('id', 'sender', 'text', 'created_at', 'channel_id', 'external_chat_id').first()
    latest_payload = None
    if latest:
        latest_payload = {
            'id': latest['id'],
            'sender': latest.get('sender') or '',
            'preview': (latest.get('text') or '')[:140],
            'created_at': latest['created_at'].strftime('%H:%M') if latest.get('created_at') else '',
            'channel_id': latest.get('channel_id'),
            'chat_id': latest.get('external_chat_id') or '',
        }

    return JsonResponse({
        'count': count,
        'incoming_new_count': incoming_new_count,
        'unanswered_count': unanswered_count,
        'unassigned_count': unassigned_count,
        'latest_incoming': latest_payload,
        'latest_incoming_id': latest['id'] if latest else 0,
    })


@login_required
def delete_internal_message(request, message_id):
    message = get_object_or_404(InternalMessage, id=message_id)
    chat_id = message.chat.id
    
    # Удалять может только автор сообщения или администратор
    if not (request.user.is_superuser or request.user.is_staff or message.sender == request.user):
        flash_messages.error(request, 'У вас нет прав на удаление этого сообщения.')
        return redirect(f"{reverse('internal_chats')}?chat={chat_id}")
        
    message.delete()
    flash_messages.success(request, 'Сообщение удалено.')
    return redirect(f"{reverse('internal_chats')}?chat={chat_id}")

@login_required
def clear_internal_chat(request, chat_id):
    chat = get_object_or_404(InternalChat, id=chat_id)
    
    # Очищать может только администратор или участник (для личных чатов)
    if not request.user.is_superuser and request.user not in chat.participants.all():
        flash_messages.error(request, 'У вас нет прав на очистку этого чата.')
        return redirect('internal_chats')
        
    chat.messages.all().delete()
    flash_messages.success(request, 'История чата очищена.')
    return redirect(f"{reverse('internal_chats')}?chat={chat_id}")