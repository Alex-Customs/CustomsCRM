"""XML-сервис деклараций: экспорт ДТ и импорт пакетов ФТС.

UI-логика самих деклараций остаётся в ``crm.views`` — здесь только
скачивание XML и загрузка выпущенных документов в БД.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from core.decorators import module_required
from .forms import DeclarationImportForm
from .models import Declaration, CurrencyRate
from .xml.export import pre_export_check
from .xml.export_extra import export_document
from .xml.imports import import_packet


def _has_access(request, decl) -> bool:
    if request.user.is_superuser or request.user.is_staff:
        return True
    if decl.declarant_id == request.user.pk:
        return True
    if decl.access_users.filter(pk=request.user.pk).exists():
        return True
    if decl.deal_id and decl.deal.responsible_id == request.user.pk:
        return True
    return False


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
@require_GET
def declaration_export(request, declaration_id):
    """Скачивание ДТ в XML ESADout_CU, готового к передаче в ФТС."""
    try:
        decl = Declaration.objects.get(pk=declaration_id)
    except Declaration.DoesNotExist:
        messages.error(request, "Декларация не найдена.")
        return redirect('declaration_list')
    if not _has_access(request, decl):
        messages.error(request, "Нет доступа к этой декларации.")
        return redirect('declaration_list')

    kind = request.GET.get('kind', 'dt')
    if kind not in ('dt', 'dts', 'kts', 'zip'):
        messages.error(request, f"Неизвестный вид документа: {kind}")
        return redirect('declaration_detail', declaration_id=decl.pk)

    errors = pre_export_check(decl) if kind in ('dt', 'zip') else (
        [] if decl.items.exists() else ["Нет ни одного товара в декларации"]
    )
    if errors:
        messages.error(
            request,
            "Декларация не готова к экспорту:<br>" + "<br>".join(errors)
        )
        return redirect('declaration_detail', declaration_id=decl.pk)

    base = decl.gtd_number or decl.pk
    try:
        if kind == 'zip':
            import io
            import zipfile
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
                for sub in ('dt', 'dts', 'kts'):
                    zf.writestr(f"{sub.upper()}_{base}.xml", export_document(decl, sub))
            payload = buf.getvalue()
            filename = f"XML_{base}.zip"
            content_type = 'application/zip'
        else:
            payload = export_document(decl, kind)
            filename = f"{kind.upper()}_{base}.xml"
            content_type = 'application/xml; charset=utf-8'
    except (ValueError, RuntimeError) as exc:
        messages.error(request, str(exc))
        return redirect('declaration_detail', declaration_id=decl.pk)

    response = HttpResponse(payload, content_type=content_type)
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response['Content-Length'] = len(payload)
    return response


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
@require_GET
def api_declaration_check(request, declaration_id):
    """Проверка декларации перед отправкой: графы + XSD-валидация ДТ."""
    from .xml.export import export_declaration

    try:
        decl = Declaration.objects.get(pk=declaration_id)
    except Declaration.DoesNotExist:
        return JsonResponse({'success': False, 'errors': ['Декларация не найдена']}, status=404)
    if not _has_access(request, decl):
        return JsonResponse({'success': False, 'error': 'Нет доступа'}, status=403)

    errors = pre_export_check(decl)
    if not errors:
        try:
            export_declaration(decl)
        except (ValueError, RuntimeError) as exc:
            errors.append(str(exc))
    return JsonResponse({'success': not errors, 'errors': errors})


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def declaration_import(request):
    """Загрузка XML/ZIP-пакета выпущенных документов ФТС."""
    if not (request.user.is_superuser or request.user.is_staff):
        messages.error(request, "Импорт XML доступен только сотрудникам.")
        return redirect('declaration_list')

    if request.method == 'POST':
        form = DeclarationImportForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded = form.cleaned_data['file']
            try:
                report = import_packet(
                    uploaded.read(), uploaded.name, user=request.user
                )
            except Exception as exc:
                messages.error(request, f"Ошибка импорта: {exc}")
            else:
                if report.ok:
                    messages.success(
                        request,
                        "Импорт выполнен: " + report.summary()
                    )
                else:
                    messages.error(
                        request,
                        "Импорт завершён с ошибками: " + " ".join(report.errors)
                        + (". " + report.summary() if report.created else "")
                    )
                for warning in report.warnings[:10]:
                    messages.warning(request, warning)
            return redirect('declaration_list')
    else:
        form = DeclarationImportForm()

    return render(request, 'declarations/import.html', {
        'form': form,
        'back_url': reverse('declaration_list'),
    })


# Явная POST-обёртка для AJAX-загрузки (если понадобится в будущем)
@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
@require_POST
def declaration_import_ajax(request):
    form = DeclarationImportForm(request.POST, request.FILES)
    if not form.is_valid():
        return HttpResponse(
            " ".join(" ".join(v) for v in form.errors.values()),
            status=400, content_type='text/plain; charset=utf-8'
        )
    uploaded = form.cleaned_data['file']
    report = import_packet(uploaded.read(), uploaded.name, user=request.user)
    return HttpResponse(
        "OK" if report.ok else "\n".join(report.errors),
        status=200 if report.ok else 400,
        content_type='text/plain; charset=utf-8'
    )


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
def api_currency_rate(request):
    """Курс валюты ЦБ РФ для автозаполнения графы 23."""
    from datetime import date as _date
    import requests as _requests
    from lxml import etree as _etree
    from decimal import Decimal as _Decimal

    code = (request.GET.get('code') or '').strip().upper()
    on_date = (request.GET.get('date') or '').strip()
    if not code:
        return JsonResponse({'success': False, 'error': 'Не указан код валюты'}, status=400)
    if code == 'RUB':
        return JsonResponse({'success': True, 'code': 'RUB', 'rate': '1.0000', 'date': on_date or str(_date.today()), 'source': 'local'})

    try:
        day = _date.fromisoformat(on_date) if on_date else _date.today()
    except ValueError:
        day = _date.today()

    row = CurrencyRate.get_rate(code, day)
    if not row:
        # Пытаемся подтянуть с сайта ЦБ РФ на указанную дату.
        try:
            resp = _requests.get(
                'https://www.cbr.ru/scripts/XML_daily.asp',
                params={'date_req': day.strftime('%d/%m/%Y')}, timeout=15,
            )
            resp.raise_for_status()
            root = _etree.fromstring(resp.content)
            actual = root.get('Date') or day.strftime('%d.%m.%Y')
            try:
                actual_date = _date(int(actual[6:10]), int(actual[3:5]), int(actual[0:2]))
            except Exception:
                actual_date = day
            for node in root.findall('Valute'):
                c = (node.findtext('CharCode') or '').strip().upper()
                if not c:
                    continue
                nominal = int(node.findtext('Nominal') or 1)
                value = _Decimal((node.findtext('Value') or '0').replace(',', '.').replace(' ', ''))
                vunit = _Decimal((node.findtext('VunitRate') or '0').replace(',', '.').replace(' ', ''))
                rate = vunit or (value / nominal if nominal else value)
                CurrencyRate.objects.update_or_create(
                    code=c, date=actual_date,
                    defaults={
                        'num_code': (node.findtext('NumCode') or '').strip(),
                        'nominal': nominal,
                        'rate': rate,
                        'source': 'cbr',
                    },
                )
            row = CurrencyRate.get_rate(code, day)
        except Exception:
            row = None

    if not row:
        return JsonResponse({'success': False, 'error': f'Курс {code} на {day:%d.%m.%Y} не найден'}, status=404)
    return JsonResponse({
        'success': True,
        'code': row.code,
        'num_code': row.num_code,
        'nominal': row.nominal,
        'rate': str(row.rate.quantize(_Decimal('0.0001'))),
        'date': row.date.isoformat(),
        'source': row.source,
    })


@login_required
@module_required('declarations', "Модуль «Декларации» отключён.")
@require_GET
def api_tnved(request):
    """Подсказка/проверка кода ТН ВЭД ЕАЭС по справочнику references.TNVED."""
    import re
    from django.db.models import Case, IntegerField, Q, When
    from references.models import TNVED

    def _row(obj):
        return {
            'code': obj.code,
            'description': obj.description,
            'duty_rate': str(obj.duty_rate) if obj.duty_rate is not None else '',
            'duty_rate_text': obj.duty_rate_text or '',
        }

    code_exact = re.sub(r'\D', '', request.GET.get('code') or '')
    if code_exact:
        obj = TNVED.objects.filter(code=code_exact, is_active=True).first()
        if not obj:
            return JsonResponse({
                'success': False,
                'error': f'Код {code_exact} не найден в справочнике ТН ВЭД',
                'results': [],
            }, status=404)
        return JsonResponse({'success': True, 'exact': True, 'results': [_row(obj)]})

    q = (request.GET.get('q') or '').strip()
    if not q:
        return JsonResponse({'success': True, 'results': [], 'total': TNVED.objects.filter(is_active=True).count()})

    digits = re.sub(r'\D', '', q)
    qs = TNVED.objects.filter(is_active=True)
    if digits and (digits.isdigit() and len(digits) >= 2 and len(digits) >= len(q) * 0.6):
        # Поиск по префиксу/коду (ввод кода или его начала)
        code_qs = qs.filter(Q(code__startswith=digits) | Q(code__icontains=digits))
        text_qs = qs.filter(description__icontains=q) if len(q) >= 3 else qs.none()
        matched = (code_qs | text_qs).annotate(
            rank=Case(When(code__startswith=digits, then=0), default=1, output_field=IntegerField())
        ).order_by('rank', 'code')[:20]
    else:
        words = [w for w in re.split(r'\s+', q.lower()) if len(w) >= 2]
        cond = Q()
        for w in words[:6]:
            cond &= Q(description__icontains=w)
        matched = qs.filter(cond).order_by('code')[:20] if words else qs.none()

    results = [_row(o) for o in matched]
    return JsonResponse({'success': True, 'exact': False, 'results': results})
