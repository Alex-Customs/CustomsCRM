# Generated manually: add M2M deals to BrokerInvoice for combined invoices.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0036_deal_notes'),
    ]

    operations = [
        migrations.AddField(
            model_name='brokerinvoice',
            name='deals',
            field=models.ManyToManyField(
                blank=True,
                related_name='broker_invoices',
                to='crm.deal',
                verbose_name='Сделки (общий счёт)',
            ),
        ),
    ]
