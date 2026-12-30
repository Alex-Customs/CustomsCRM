"""Единые счётчики и быстрые фильтры для внешних сообщений."""
from django.db.models import Exists, OuterRef

from .models import Message

QUICK_FILTERS = ('all', 'new', 'unanswered', 'unassigned')


def incoming_messages_qs():
    return Message.objects.filter(direction='in', is_rejected=False)


def reply_exists_subquery():
    """Исходящее сообщение в том же чате, отправленное после входящего."""
    return Message.objects.filter(
        channel_id=OuterRef('channel_id'),
        external_chat_id=OuterRef('external_chat_id'),
        direction='out',
        id__gt=OuterRef('pk'),
    )


def unanswered_messages_qs(qs=None):
    qs = qs if qs is not None else incoming_messages_qs()
    return qs.annotate(has_reply=Exists(reply_exists_subquery())).filter(
        has_reply=False, no_reply_needed=False
    )


def message_counts():
    incoming_qs = incoming_messages_qs()
    return {
        'incoming_new_count': incoming_qs.filter(is_read=False).count(),
        'unassigned_count': incoming_qs.filter(deal__isnull=True).count(),
        'unanswered_count': unanswered_messages_qs(incoming_qs).count(),
        'no_reply_needed_count': incoming_qs.filter(no_reply_needed=True).count(),
    }


def normalize_quick_filter(value):
    return value if value in QUICK_FILTERS else 'all'


def quick_filter_urls(request):
    """URL для кнопок быстрой фильтрации с сохранением остальных GET-параметров."""
    base = request.GET.copy()
    urls = {}
    for key in QUICK_FILTERS:
        params = base.copy()
        params['filter'] = key
        urls[key] = '?' + params.urlencode()
    return urls
