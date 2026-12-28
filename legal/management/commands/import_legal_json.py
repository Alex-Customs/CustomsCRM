import hashlib
import json
from datetime import date, datetime

from django.core.management.base import BaseCommand
from django.db import transaction

from legal.indexing import rebuild_search_vectors
from legal.models import (
    Amendment, DocumentFragment, DocumentRelation, DocumentVersion,
    LegalDocument, TradeMeasure,
)


def _parse_date(value):
    if not value or isinstance(value, date):
        return value or None
    for fmt in ('%Y-%m-%d', '%d.%m.%Y'):
        try:
            return datetime.strptime(str(value), fmt).date()
        except ValueError:
            continue
    return None


class Command(BaseCommand):
    help = 'Импорт НПА из JSON (карточка + редакция + фрагменты + связи/меры)'

    def add_arguments(self, parser):
        parser.add_argument('path', help='Путь к JSON-файлу (один объект или массив объектов)')
        parser.add_argument('--reindex', action='store_true', help='Перестроить FTS после импорта')

    @transaction.atomic
    def handle(self, *args, **opts):
        with open(opts['path'], encoding='utf-8') as fh:
            data = json.load(fh)
        items = data if isinstance(data, list) else [data]
        total_frags = 0
        for item in items:
            total_frags += self._import_one(item)
        if opts['reindex']:
            rebuild_search_vectors()
        self.stdout.write(self.style.SUCCESS(
            f'Импортировано актов: {len(items)}, фрагментов: {total_frags}'))

    def _import_one(self, data):
        doc_data = data['document']
        ver_data = data.get('version') or {}
        source_hash = hashlib.sha256(
            json.dumps(data, ensure_ascii=False, sort_keys=True).encode('utf-8')
        ).hexdigest()

        doc, _ = LegalDocument.objects.update_or_create(
            doc_type=doc_data['doc_type'],
            issuer=doc_data.get('issuer', ''),
            number=doc_data.get('number', ''),
            date_signed=_parse_date(doc_data.get('date_signed')),
            defaults={
                'title': doc_data.get('title', ''),
                'status': doc_data.get('status', LegalDocument.Status.ACTIVE),
                'jurisdiction': doc_data.get('jurisdiction', 'EAEU'),
                'official_url': doc_data.get('official_url', ''),
                'source_hash': source_hash,
            },
        )

        valid_from = _parse_date(ver_data.get('valid_from')) or doc.date_signed or date.today()
        version, created = DocumentVersion.objects.get_or_create(
            document=doc,
            valid_from=valid_from,
            defaults={
                'version_no': ver_data.get('version_no', 1),
                'valid_to': _parse_date(ver_data.get('valid_to')),
                'is_current': bool(ver_data.get('is_current', True)),
                'note': ver_data.get('note', ''),
            },
        )
        if not created:
            version.fragments.all().delete()

        is_current = bool(ver_data.get('is_current', True))
        if is_current:
            DocumentVersion.objects.filter(document=doc).exclude(pk=version.pk).update(is_current=False)
            if doc.status == LegalDocument.Status.REPEALED:
                doc.status = LegalDocument.Status.ACTIVE
                doc.save(update_fields=['status'])

        id_map = {}
        for i, f in enumerate(data.get('fragments', []), start=1):
            text = f.get('text', '') or ''
            frag = DocumentFragment.objects.create(
                version=version,
                parent=id_map.get(f.get('parent')),
                level=f.get('level', 'paragraph'),
                number=f.get('number', ''),
                title=f.get('title', ''),
                path=f.get('path', ''),
                sort_order=f.get('sort_order', i),
                text=text,
                text_plain=' '.join(text.split()),
            )
            if f.get('id') is not None:
                id_map[str(f['id'])] = frag
        rebuild_search_vectors(version.fragments.all())

        for a in data.get('amendments', []):
            changer = LegalDocument.objects.filter(number=a.get('changer_number', '')).first()
            if not changer:
                self.stderr.write(f'  ! изменитель не найден: {a.get("changer_number")} — пропуск')
                continue
            Amendment.objects.update_or_create(
                target_document=doc, changer_document=changer,
                change_type=a.get('change_type', Amendment.ChangeType.AMEND),
                effective_date=_parse_date(a.get('effective_date')),
                defaults={
                    'target_fragment': id_map.get(str(a.get('target_fragment'))) if a.get('target_fragment') else None,
                    'before_text': a.get('before_text', ''),
                    'after_text': a.get('after_text', ''),
                    'summary': a.get('summary', ''),
                },
            )

        for r in data.get('relations', []):
            target = LegalDocument.objects.filter(number=r.get('to_number', '')).first()
            if not target:
                self.stderr.write(f'  ! связанный акт не найден: {r.get("to_number")} — пропуск')
                continue
            from_frag = id_map.get(str(r.get('from'))) if r.get('from') else None
            if not from_frag:
                continue
            DocumentRelation.objects.get_or_create(
                from_fragment=from_frag, to_document=target,
                relation_type=r.get('type', DocumentRelation.RelationType.CITES),
            )

        for m in data.get('measures', []):
            TradeMeasure.objects.update_or_create(
                legal_basis=doc,
                measure_type=m.get('measure_type', 'cert'),
                hs_from=m.get('hs_from', ''),
                hs_to=m.get('hs_to', m.get('hs_from', '')),
                country_code=(m.get('country_code', '') or '').upper()[:2],
                direction=m.get('direction', TradeMeasure.Direction.IMPORT),
                valid_from=_parse_date(m.get('valid_from')),
                defaults={
                    'basis_fragment': id_map.get(str(m['basis_fragment'])) if m.get('basis_fragment') else None,
                    'condition': m.get('condition', ''),
                    'required_doc': m.get('required_doc', ''),
                    'issuing_body': m.get('issuing_body', ''),
                    'valid_to': _parse_date(m.get('valid_to')),
                },
            )

        self.stdout.write(f'OK: {doc} / ред. с {version.valid_from} / фрагментов: {version.fragments.count()}')
        return version.fragments.count()
