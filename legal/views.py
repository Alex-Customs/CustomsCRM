from datetime import date, datetime

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from .models import (
    DocumentRelation, DocumentVersion, LegalDocument, LegalNote, TradeMeasure,
)
from .search import get_version_on_date, get_versions_diff, parse_query, search_legal, search_measures


def _parse_date(value):
    if not value:
        return None
    for fmt in ('%Y-%m-%d', '%d.%m.%Y'):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _parse_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@login_required
@require_GET
def legal_index(request):
    """Страница поиска по НПА и подбора разрешительных документов."""
    q = (request.GET.get('q') or '').strip()
    hs = (request.GET.get('hs') or '').strip()
    country = (request.GET.get('country') or '').strip().upper()[:2]
    direction = (request.GET.get('direction') or 'import').strip()
    date_raw = (request.GET.get('date') or '').strip()
    on_date = _parse_date(date_raw) or date.today()
    doc_type = (request.GET.get('type') or '').strip()
    include_history = request.GET.get('history') == '1'
    limit = min(max(_parse_int(request.GET.get('limit'), 30), 1), 100)

    results = None
    measures = None
    parsed = None
    if q:
        parsed = parse_query(q)
        results = search_legal(q, on_date=on_date if not parsed.date_on else None,
                               doc_type=doc_type, include_history=include_history, limit=limit)
        if parsed.hs_code or parsed.intent == 'measure_lookup':
            measures = search_measures(hs_code=parsed.hs_code, country_code=country,
                                       direction=direction, on_date=on_date)
    if hs:
        measures = search_measures(hs_code=hs, country_code=country,
                                   direction=direction, on_date=on_date)

    return render(request, 'legal/index.html', {
        'q': q, 'hs': hs, 'country': country, 'direction': direction,
        'date_raw': date_raw or on_date.strftime('%d.%m.%Y'),
        'on_date': on_date, 'doc_type': doc_type, 'include_history': include_history,
        'doc_types': LegalDocument.DocType.choices,
        'results': results, 'measures': measures, 'parsed': parsed,
    })


@login_required
def legal_document_detail(request, doc_id):
    """Карточка акта: редакции, фрагменты, изменения, связи, заметки."""
    doc = get_object_or_404(LegalDocument, pk=doc_id)

    if request.method == 'POST':
        body = (request.POST.get('body') or '').strip()
        if body:
            LegalNote.objects.create(
                document=doc,
                version_id=_parse_int(request.POST.get('version')) or None,
                fragment_id=_parse_int(request.POST.get('fragment')) or None,
                note_type=request.POST.get('note_type') or LegalNote.NoteType.COMMENT,
                body=body,
                author=request.user,
                visibility=request.POST.get('visibility') or LegalNote.Visibility.TEAM,
            )
        return redirect('legal_document_detail', doc_id=doc.pk)

    versions = doc.versions.all()
    version_id = _parse_int(request.GET.get('version'))
    version = next((v for v in versions if v.pk == version_id), None) if version_id else None
    if version is None:
        version = versions.filter(is_current=True).first() or versions.first()

    fragments = version.fragments.all().select_related('version') if version else []
    on_date = _parse_date(request.GET.get('date')) or date.today()
    notes = doc.notes.select_related('author', 'version', 'fragment')
    if request.user.is_authenticated:
        notes = notes.filter(visibility=LegalNote.Visibility.TEAM) | doc.notes.filter(
            visibility=LegalNote.Visibility.PRIVATE, author=request.user)
    notes = notes.order_by('-created_at')

    return render(request, 'legal/document.html', {
        'doc': doc,
        'versions': versions,
        'version': version,
        'fragments': fragments,
        'on_date': on_date,
        'fragments_on_date': get_version_on_date(doc.pk, on_date),
        'notes': notes,
        'note_types': LegalNote.NoteType.choices,
        'amendments': doc.amendments_received.select_related('changer_document')[:50],
        'relations': DocumentRelation.objects.filter(
            from_fragment__version__document=doc
        ).select_related('from_fragment', 'to_document')[:50],
        'measures': TradeMeasure.objects.filter(legal_basis=doc),
    })


@login_required
@require_GET
def legal_document_diff(request, doc_id):
    doc = get_object_or_404(LegalDocument, pk=doc_id)
    versions = list(doc.versions.all())
    from_id = _parse_int(request.GET.get('from'), versions[1].pk if len(versions) > 1 else 0)
    to_id = _parse_int(request.GET.get('to'), versions[0].pk if versions else 0)
    data = get_versions_diff(doc.pk, from_id, to_id) if from_id and to_id else {
        'document_id': doc.pk, 'from_version_id': from_id, 'to_version_id': to_id,
        'count': 0, 'changes': [],
    }
    return render(request, 'legal/diff.html', {
        'doc': doc, 'versions': versions, 'from_id': from_id, 'to_id': to_id, 'diff': data,
    })


# ============================================================
# API (UI + будущий ИИ-агент)
# ============================================================

@login_required
@require_GET
def api_legal_search(request):
    q = (request.GET.get('q') or '').strip()
    if not q:
        return JsonResponse({'error': 'q is required'}, status=400)
    try:
        limit = min(max(int(request.GET.get('limit') or 30), 1), 100)
    except ValueError:
        limit = 30
    return JsonResponse(search_legal(
        q,
        on_date=_parse_date(request.GET.get('date')),
        doc_type=(request.GET.get('type') or '').strip(),
        include_history=request.GET.get('history') == '1',
        limit=limit,
    ))


@login_required
@require_GET
def api_legal_measures(request):
    hs = (request.GET.get('hs') or '').strip()
    if not hs:
        return JsonResponse({'error': 'hs is required'}, status=400)
    return JsonResponse(search_measures(
        hs_code=hs,
        country_code=(request.GET.get('country') or '').strip().upper()[:2],
        direction=(request.GET.get('direction') or 'import').strip(),
        on_date=_parse_date(request.GET.get('date')),
    ))


@login_required
@require_GET
def api_legal_document(request, doc_id):
    """Карточка акта в JSON: редакции, действующие фрагменты на дату, меры."""
    doc = get_object_or_404(LegalDocument, pk=doc_id)
    on_date = _parse_date(request.GET.get('date')) or date.today()
    return JsonResponse({
        'document': {
            'id': doc.pk, 'doc_type': doc.doc_type, 'issuer': doc.issuer,
            'number': doc.number, 'date_signed': doc.date_signed.isoformat() if doc.date_signed else None,
            'title': doc.title, 'status': doc.status, 'jurisdiction': doc.jurisdiction,
            'official_url': doc.official_url,
        },
        'versions': [{
            'id': v.pk, 'version_no': v.version_no,
            'valid_from': v.valid_from.isoformat(),
            'valid_to': v.valid_to.isoformat() if v.valid_to else None,
            'is_current': v.is_current,
            'amendment_document_id': v.amendment_document_id,
        } for v in doc.versions.all()],
        'fragments_on_date': get_version_on_date(doc.pk, on_date),
        'measures': [{
            'id': m.pk, 'measure_type': m.measure_type,
            'hs_from': m.hs_from, 'hs_to': m.hs_to,
            'required_doc': m.required_doc, 'issuing_body': m.issuing_body,
            'condition': m.condition, 'basis_fragment_id': m.basis_fragment_id,
        } for m in TradeMeasure.objects.filter(legal_basis=doc)],
    })


@login_required
@require_GET
def api_legal_diff(request, doc_id):
    doc = get_object_or_404(LegalDocument, pk=doc_id)
    from_id = _parse_int(request.GET.get('from'))
    to_id = _parse_int(request.GET.get('to'))
    if not from_id or not to_id:
        return JsonResponse({'error': 'from and to version ids are required'}, status=400)
    if not DocumentVersion.objects.filter(document=doc, pk__in=[from_id, to_id]).count() == 2:
        return JsonResponse({'error': 'versions do not belong to document'}, status=400)
    return JsonResponse(get_versions_diff(doc.pk, from_id, to_id))


@login_required
@require_POST
def api_legal_notes(request):
    """Создание комментария / аналитической записки."""
    doc_id = _parse_int(request.POST.get('document'))
    body = (request.POST.get('body') or '').strip()
    if not doc_id or not body:
        return JsonResponse({'error': 'document and body are required'}, status=400)
    doc = get_object_or_404(LegalDocument, pk=doc_id)
    note_type = request.POST.get('note_type') or LegalNote.NoteType.COMMENT
    if note_type not in LegalNote.NoteType.values:
        note_type = LegalNote.NoteType.COMMENT
    visibility = request.POST.get('visibility') or LegalNote.Visibility.TEAM
    if visibility not in LegalNote.Visibility.values:
        visibility = LegalNote.Visibility.TEAM
    note = LegalNote.objects.create(
        document=doc,
        version_id=_parse_int(request.POST.get('version')) or None,
        fragment_id=_parse_int(request.POST.get('fragment')) or None,
        note_type=note_type,
        body=body,
        author=request.user,
        visibility=visibility,
    )
    return JsonResponse({
        'id': note.pk, 'document_id': doc.pk, 'note_type': note.note_type,
        'body': note.body, 'author': request.user.username, 'created_at': note.created_at.isoformat(),
    }, status=201)
