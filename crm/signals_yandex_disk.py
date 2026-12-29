"""Сигналы синхронизации с Яндекс.Диском."""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from crm.models import Deal, Document
from crm.services_yandex_disk import delete_document_from_disk, ensure_deal_folder, sync_document


@receiver(post_save, sender=Deal)
def create_deal_folder_on_yandex_disk(sender, instance, created, **kwargs):
    if created:
        ensure_deal_folder(instance)


@receiver(post_save, sender=Document)
def upload_document_to_yandex_disk(sender, instance, created, **kwargs):
    if created:
        sync_document(instance)


@receiver(post_delete, sender=Document)
def delete_document_from_yandex_disk(sender, instance, **kwargs):
    delete_document_from_disk(instance)
