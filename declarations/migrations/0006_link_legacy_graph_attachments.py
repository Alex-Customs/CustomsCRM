"""Привязать существующие вложения граф к общим пояснениям."""
from django.db import migrations


def link_attachments(apps, schema_editor):
    Explanation = apps.get_model('declarations', 'DeclarationGraphExplanation')
    Attachment = apps.get_model('declarations', 'DeclarationGraphAttachment')
    codes = list(Attachment.objects.exclude(graph_code='').values_list('graph_code', flat=True).distinct())
    for code in codes:
        expl, _ = Explanation.objects.get_or_create(graph_code=code)
        Attachment.objects.filter(graph_code=code, explanation__isnull=True).update(explanation=expl)


def unlink_attachments(apps, schema_editor):
    Attachment = apps.get_model('declarations', 'DeclarationGraphAttachment')
    Attachment.objects.filter(explanation__isnull=False).update(explanation=None)


class Migration(migrations.Migration):
    dependencies = [
        ('declarations', '0005_alter_declarationgraphattachment_options_and_more'),
    ]

    operations = [
        migrations.RunPython(link_attachments, unlink_attachments),
    ]
