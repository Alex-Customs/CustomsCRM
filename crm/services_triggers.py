from django.utils import timezone
from .models import Deal, PipelineStage, DealHistory, Task
from .utils import create_tasks_for_stage


def get_next_stage(deal):
    """
    Возвращает следующий этап для сделки с учётом её типа работы.
    Если этап не найден — возвращает None.
    """
    if not deal.stage_ref:
        # Если этап не задан, берём первый активный для этого типа работы
        return PipelineStage.objects.filter(
            is_active=True, 
            work_type=deal.work_type
        ).order_by('order').first()
    
    return PipelineStage.objects.filter(
        is_active=True,
        work_type=deal.work_type,
        order__gt=deal.stage_ref.order
    ).order_by('order').first()


def get_closing_stage(deal):
    """Возвращает этап «Закрыта» (или «Успешно реализована»)."""
    stage = PipelineStage.objects.filter(
        name__icontains="Закрыт",
        is_active=True
    ).first()
    if not stage:
        stage = PipelineStage.objects.filter(
            name__icontains="Реализован",
            is_active=True
        ).first()
    return stage


def get_lost_stage(deal):
    """Возвращает этап «Отказ»."""
    return PipelineStage.objects.filter(
        name__icontains="Отказ",
        is_active=True
    ).first()


def move_deal_to_stage(deal, new_stage, user=None, reason=""):
    """
    Переводит сделку на новый этап с записью в историю и созданием задач.
    Возвращает True, если этап действительно изменился.
    """
    if not new_stage or deal.stage_ref_id == new_stage.id:
        return False
    
    old_stage = deal.stage_ref
    deal.stage_ref = new_stage
    deal.save(update_fields=['stage_ref'])
    
    # Пишем в историю
    DealHistory.objects.create(
        deal=deal,
        user=user,
        field_name="Этап (авто)",
        old_value=old_stage.name if old_stage else "—",
        new_value=f"{new_stage.name}" + (f" ({reason})" if reason else ""),
    )
    
    # Создаём задачи по шаблонам нового этапа
    create_tasks_for_stage(deal, new_stage, user or deal.responsible)
    
    return True


def check_checklist_trigger(deal, user=None):
    """
    Проверяет триггер: 100% сбор документов → следующий этап.
    Возвращает True, если этап сменился.
    """
    # Считаем документы только по текущему типу операции (импорт/экспорт)
    total = deal.checklist.filter(operation_type=deal.checklist_type).count()
    received = deal.checklist.filter(
        operation_type=deal.checklist_type, 
        is_received=True
    ).count()
    
    if total == 0 or total != received:
        return False  # Не все собраны или чек-лист пуст
    
    # Ищем следующий этап
    next_stage = get_next_stage(deal)
    if not next_stage:
        return False  # Следующего нет — некуда двигать
    
    return move_deal_to_stage(
        deal, next_stage, user=user,
        reason="100% сбор документов"
    )


def check_payment_trigger(deal, user=None):
    """
    Проверяет триггер: оплата получена → следующий этап.
    (Опционально, если нужно)
    """
    if not deal.is_paid:
        return False
    
    next_stage = get_next_stage(deal)
    if not next_stage:
        return False
    
    return move_deal_to_stage(
        deal, next_stage, user=user,
        reason="Оплата получена"
    )


def process_triggers(deal, user=None):
    """
    Главная точка входа: запускает все триггеры для сделки.
    Вызывается из views при изменении чек-листа, оплаты и т.д.
    Возвращает список сработавших триггеров.
    """
    fired = []
    
    if check_checklist_trigger(deal, user):
        fired.append("100% сбор документов")
    
    # Раскомментируйте, если хотите триггер по оплате:
    # if check_payment_trigger(deal, user):
    #     fired.append("Оплата получена")
    
    return fired