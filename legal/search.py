"""Гибридный поиск по информационно-правовой базе.

MVP-каналы: точный по реквизитам (SQL) + Postgres FTS + pg_trgm.
Расширение без смены API: добавить vector_channel() (pgvector) и/или
opensearch_channel(), слить их через rrf_merge() с теми же fragment_id.
"""
import re
from dataclasses import dataclass, asdict
from datetime import date

from django.contrib.postgres.search import SearchQuery, SearchRank, TrigramSimilarity
from django.db.models import F, Q, Value, FloatField
from django.db.models.functions import Greatest

from .models import DocumentFragment, TradeMeasure, normalize_hs, hs_range_bounds

RRF_K = 60


@dataclass
class ParsedQuery:
    raw: str
    number: str = ''
    article: str = ''
    paragraph: str = ''
    hs_code: str = ''
    date_on: date | None = None
    intent: str = 'search'  # search | measure_lookup


def parse_query(q: str) -> ParsedQuery:
    raw = (q or '').strip()
    p = ParsedQuery(raw=raw)
    low = raw.lower()

    # Дата действия: "на 01.03.2026" / "по состоянию на 01.03.2026" / ISO
    md = re.search(r'(?:на|по состоянию на)\s*(\d{2})\.(\d{2})\.(\d{4})', low)
    if md:
        try:
            p.date_on = date(int(md.group(3)), int(md.group(2)), int(md.group(1)))
        except ValueError:
            pass
    if not p.date_on:
        iso = re.search(r'\b(\d{4})-(\d{2})-(\d{2})\b', low)
        if iso:
            try:
                p.date_on = date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
            except ValueError:
                pass

    # ТН ВЭД (4–10 цифр, опционально с пробелами)
    mhs = re.search(r'\b(\d{4}(?:[\s-]?\d{2}){0,3})\b', raw)
    if mhs:
        p.hs_code = normalize_hs(mhs.group(1))
        if len(p.hs_code) < 4:
            p.hs_code = ''

    # Статья / пункт (извлекаем до номера акта, чтобы не перепутать)
    ma = re.search(r'ст(?:ать[ьяюёй]?)?\.?\s*(\d+(?:\.\d+)?)', low)
    if ma:
        p.article = ma.group(1)
    mp = re.search(r'(?:под)?п(?:ункт)?\.?\s*(\d+(?:\.\d+)*)', low)
    if mp:
        p.paragraph = mp.group(1)

    # Номер акта в приоритетном порядке
    text_for_number = re.sub(r'\d{4}(?:[\s-]?\d{2}){0,3}', ' ', raw)  # убрать ТН ВЭД
    patterns = [
        r'(\d{1,5}(?:[-/]\d{1,5})?\s*-фз)',
        r'(?:постановление|пп\.?)\s*(?:правительства\s*(?:рф)?)?\s*№?\s*(\d{1,5})',
        r'(?:решение|приказ|распоряжение|указ|тех(?:нический)?\s*регламент)\s*[^,.;]{0,40}?№?\s*(\d{1,5})',
        r'(?:№|n|no)\s*\.?\s*(\d{1,5}(?:[-/]\w+)?)',
        r'(?<!\d)(\d{3,5})(?!\d)',
    ]
    for pat in patterns:
        m = re.search(pat, text_for_number, re.I)
        if m:
            p.number = m.group(1).replace(' ', '').upper()
            break

    measure_words = ('сертификат', 'декларац', 'разреш', 'лиценз', 'сгр', 'квота', 'запрет',
                     'ограничен', 'санитар', 'ветеринар', 'карантин', 'нотификац', ' нужн')
    if p.hs_code and any(w in low for w in measure_words):
        p.intent = 'measure_lookup'
    return p


def _valid_on(qs, on_date: date | None, include_history=False):
    if include_history:
        return qs
    d = on_date or date.today()
    return qs.filter(version__valid_from__lte=d).filter(
        Q(version__valid_to__isnull=True) | Q(version__valid_to__gt=d)
    )


def rrf_merge(channels, boosts=None):
    """channels: list of (name, [(rank, fragment_id), ...]) -> {fragment_id: score}."""
    scores = {}
    for name, rows in channels:
        for rank, fid in rows:
            scores[fid] = scores.get(fid, 0.0) + 1.0 / (RRF_K + rank)
    for fid, delta in (boosts or {}).items():
        scores[fid] = scores.get(fid, 0.0) + delta
    return dict(sorted(scores.items(), key=lambda kv: (-kv[1], kv[0])))


def _ranked_rows(qs, limit=80):
    return list(enumerate(qs[:limit], start=1))


def search_legal(query: str, *, on_date: date | None = None, doc_type: str = '',
                 include_history=False, limit=30):
    """Гибридный поиск: exact + FTS + trigram, с фильтром действия на дату."""
    pq = parse_query(query)
    d = on_date or pq.date_on or date.today()

    base = DocumentFragment.objects.select_related('version', 'version__document')
    base = _valid_on(base, d, include_history=include_history)
    if include_history:
        base = base.filter(version__document__status__in=['active', 'repealed'])
    else:
        base = base.filter(version__document__status='active')
    if doc_type:
        base = base.filter(version__document__doc_type=doc_type)

    channels = []
    exact = base
    if pq.number:
        exact = exact.filter(
            Q(version__document__number__iexact=pq.number) |
            Q(version__document__title__icontains=pq.number) |
            Q(path__icontains=pq.number)
        )
    if pq.article:
        exact = exact.filter(
            Q(number__iexact=pq.article) |
            Q(path__icontains=f'Ст.{pq.article}') |
            Q(path__icontains=f'Статья {pq.article}') |
            Q(path__icontains=f'/п.{pq.article}')
        )
    if pq.paragraph:
        exact = exact.filter(Q(path__icontains=f'п.{pq.paragraph}') | Q(number__iexact=pq.paragraph))
    if pq.number or pq.article or pq.paragraph:
        channels.append(('exact', [(rank, r.id) for rank, r in _ranked_rows(exact)]))

    sq = SearchQuery(pq.raw, search_type='websearch', config='russian') if pq.raw else None
    if sq:
        fts_qs = (base.filter(search_vector=sq)
                  .annotate(fts=SearchRank(F('search_vector'), sq))
                  .order_by('-fts', 'sort_order', 'id'))
        channels.append(('fts', [(rank, r.id) for rank, r in _ranked_rows(fts_qs)]))

    if pq.raw and len(pq.raw) >= 3:
        trgm_qs = (base
                   .annotate(trgm=Greatest(
                       TrigramSimilarity('text_plain', pq.raw),
                       TrigramSimilarity('path', pq.raw),
                       TrigramSimilarity('version__document__title', pq.raw),
                   ))
                   .filter(trgm__gt=0.08)
                   .order_by('-trgm', 'sort_order', 'id'))
        #Trigram-канал даёт больше шума, поэтому берём только top-40
        channels.append(('trgm', [(rank, r.id) for rank, r in _ranked_rows(trgm_qs, limit=40)]))

    # Бусты к каноническим совпадениям
    exact_doc_boost = {}
    if pq.number or pq.article or pq.paragraph:
        for rank, frag in _ranked_rows(exact, limit=100):
            delta = 0.0
            doc = frag.version.document
            if pq.number and (doc.number or '').upper() == pq.number:
                delta += 0.05
            if pq.article and frag.number == pq.article:
                delta += 0.03
            if pq.paragraph and pq.paragraph in (frag.path or ''):
                delta += 0.02
            if frag.version.is_current:
                delta += 0.005
            if delta:
                exact_doc_boost[frag.id] = delta

    # TODO (этап 2): channels.append(('vector', vector_channel(pq.raw, on_date=d)))
    # TODO (этап 2): channels.append(('opensearch', opensearch_channel(pq.raw, on_date=d)))
    merged = rrf_merge(channels, exact_doc_boost)

    wanted = list(merged.keys())[:limit]
    frags = {f.id: f for f in DocumentFragment.objects.select_related(
        'version', 'version__document').filter(id__in=wanted)}
    why_map = {}
    for name, rows in channels:
        for _, fid in rows:
            why_map.setdefault(fid, set()).add(name)

    results = []
    for fid in wanted:
        frag = frags.get(fid)
        if not frag:
            continue
        doc = frag.version.document
        results.append({
            'score': round(merged[fid], 5),
            'why': sorted(why_map.get(fid, set())),
            'document': {
                'id': doc.id, 'type': doc.doc_type, 'number': doc.number,
                'date_signed': doc.date_signed.isoformat() if doc.date_signed else None,
                'title': doc.title, 'issuer': doc.issuer, 'status': doc.status,
            },
            'version': {
                'id': frag.version_id,
                'valid_from': frag.version.valid_from.isoformat(),
                'valid_to': frag.version.valid_to.isoformat() if frag.version.valid_to else None,
                'is_current': frag.version.is_current,
            },
            'fragment': {
                'id': frag.id, 'level': frag.level, 'number': frag.number,
                'path': frag.path, 'title': frag.title,
                'snippet': (frag.text_plain or frag.text)[:500],
            },
        })
    return {
        'query': {**asdict(pq), 'date_on': d.isoformat()},
        'count': len(results),
        'results': results,
    }


def get_version_on_date(document_id: int, on_date: date | None = None):
    d = on_date or date.today()
    qs = DocumentFragment.objects.filter(version__document_id=document_id)
    qs = _valid_on(qs, d, include_history=True).select_related('version', 'version__document')
    return [{'id': f.id, 'path': f.path, 'number': f.number, 'title': f.title,
             'text': f.text_plain or f.text, 'version_id': f.version_id} for f in qs.order_by('sort_order', 'id')]


def get_versions_diff(document_id: int, from_version_id: int, to_version_id: int):
    """Сравнение двух редакций по пути/номеру фрагмента (дешёвый MVP-diff)."""
    old = {f.path or f.number: (f.text_plain or f.text)
           for f in DocumentFragment.objects.filter(version_id=from_version_id)}
    new = {f.path or f.number: (f.text_plain or f.text)
           for f in DocumentFragment.objects.filter(version_id=to_version_id)}
    changes = []
    for key in sorted(set(old) | set(new)):
        if old.get(key) != new.get(key):
            changes.append({
                'path': key,
                'before': old.get(key, ''),
                'after': new.get(key, ''),
                'change': 'added' if key not in old else ('removed' if key not in new else 'modified'),
            })
    return {'document_id': document_id, 'from_version_id': from_version_id,
            'to_version_id': to_version_id, 'count': len(changes), 'changes': changes}


def search_measures(*, hs_code: str, country_code: str = '', direction: str = 'import',
                    on_date: date | None = None):
    code = normalize_hs(hs_code)
    d = on_date or date.today()
    qs = TradeMeasure.objects.select_related('legal_basis', 'basis_fragment', 'basis_fragment__version')
    if direction:
        qs = qs.filter(Q(direction=direction) | Q(direction='both'))
    qs = qs.filter(Q(valid_from__isnull=True) | Q(valid_from__lte=d))
    qs = qs.filter(Q(valid_to__isnull=True) | Q(valid_to__gt=d))
    if country_code:
        qs = qs.filter(Q(country_code='') | Q(country_code__iexact=country_code))

    lo = hs_range_bounds(code) if code else None
    hi = hs_range_bounds(code, upper=True) if code else None
    if code:
        qs = qs.filter(hs_from__lte=hi, hs_to__gte=lo)

    matched = []
    for m in qs.order_by('measure_type', 'hs_from', 'id'):
        if code and not m.matches_hs(code):
            # селектор по строкам может пропустить нестандартные форматы, но matches_hs точнее
            pass
        matched.append({
            'id': m.id,
            'measure_type': m.measure_type,
            'hs_from': m.hs_from, 'hs_to': m.hs_to,
            'country_code': m.country_code, 'direction': m.direction,
            'required_doc': m.required_doc,
            'issuing_body': m.issuing_body,
            'condition': m.condition,
            'valid_from': m.valid_from.isoformat() if m.valid_from else None,
            'valid_to': m.valid_to.isoformat() if m.valid_to else None,
            'legal_basis': {
                'id': m.legal_basis_id,
                'title': str(m.legal_basis),
                'number': m.legal_basis.number,
            },
            'basis_fragment': ({
                'id': m.basis_fragment_id,
                'path': m.basis_fragment.path,
                'snippet': (m.basis_fragment.text_plain or m.basis_fragment.text)[:300],
            } if m.basis_fragment_id else None),
        })
    return {'hs_code': code, 'country_code': country_code, 'direction': direction,
            'date': d.isoformat(), 'count': len(matched), 'results': matched}
