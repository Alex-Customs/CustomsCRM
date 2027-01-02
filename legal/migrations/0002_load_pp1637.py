from pathlib import Path

from django.core.management import call_command
from django.db import migrations


DATA_FILE = Path(__file__).resolve().parents[1] / 'examples' / 'pp1637_customs_fees.json'


def load_pp1637(apps, schema_editor):
    if DATA_FILE.exists():
        call_command('import_legal_json', str(DATA_FILE), verbosity=0)


class Migration(migrations.Migration):

    dependencies = [
        ('legal', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(load_pp1637, migrations.RunPython.noop),
    ]
