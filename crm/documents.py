import io
import os
import reportlab
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


def _register_fonts():
    """Регистрирует кириллический шрифт для reportlab."""
    # 1. DejaVuSans в папке проекта
    font_path = os.path.join(os.path.dirname(__file__), 'fonts', 'DejaVuSans.ttf')
    if os.path.exists(font_path):
        pdfmetrics.registerFont(TTFont('CustomFont', font_path))
        return 'CustomFont'

    # 2. Arial из Windows
    arial_path = r"C:\Windows\Fonts\arial.ttf"
    if os.path.exists(arial_path):
        pdfmetrics.registerFont(TTFont('CustomFont', arial_path))
        return 'CustomFont'

    # 3. Встроенный (без кириллицы) — на крайний случай
    return 'Helvetica'


def _get_styles(font_name):
    """Возвращает набор стилей для PDF."""
    styles = getSampleStyleSheet()
    return {
        'normal': ParagraphStyle('Normal', parent=styles['Normal'], fontName=font_name, fontSize=11, leading=14),
        'title': ParagraphStyle('Title', parent=styles['Heading1'], fontName=font_name, fontSize=14, alignment=1, spaceAfter=20),
        'section': ParagraphStyle('Section', parent=styles['Heading2'], fontName=font_name, fontSize=12, spaceBefore=12, spaceAfter=6),
    }


# ============================================================
#  ДОГОВОР
# ============================================================
def generate_contract_docx(deal):
    """Генерирует договор в формате .docx."""
    doc = Document()

    style = doc.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = Pt(12)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(f"ДОГОВОР № {deal.contract_number or '___'}\n"
                        f"на оказание брокерских услуг\n"
                        f"г. ______________                {deal.contract_date.strftime('%d.%m.%Y') if deal.contract_date else '«___» __________ 20__ г.'}")
    run.bold = True
    run.font.size = Pt(14)

    doc.add_paragraph()

    company = deal.company
    broker = deal.broker

    doc.add_paragraph(
        f"{company.name}, именуемое в дальнейшем «Заказчик», "
        f"в лице ______________________, действующего на основании Устава, с одной стороны, и "
        f"{broker.name if broker else '_________________________'}, именуемое в дальнейшем «Исполнитель», "
        f"в лице {broker.director if broker and broker.director else '______________________'}, "
        f"действующего на основании Устава, с другой стороны, заключили настоящий Договор о нижеследующем:"
    )

    sections = [
        ("1. ПРЕДМЕТ ДОГОВОРА",
         f"1.1. Исполнитель обязуется оказать Заказчику услуги по таможенному оформлению "
         f"(вид работы: {deal.get_work_type_display()}), а Заказчик обязуется принять и оплатить эти услуги.\n"
         f"1.2. Стоимость услуг по настоящему Договору составляет {deal.amount} ₽."),
        ("2. ПРАВА И ОБЯЗАННОСТИ СТОРОН",
         "2.1. Исполнитель обязуется оказать услуги качественно и в срок.\n"
         "2.2. Заказчик обязуется предоставить все необходимые документы и оплатить услуги."),
        ("3. СТОИМОСТЬ И ПОРЯДОК РАСЧЁТОВ",
         f"3.1. Общая стоимость услуг — {deal.amount} ₽.\n"
         "3.2. Оплата производится путём перечисления денежных средств на расчётный счёт Исполнителя."),
        ("4. РЕКВИЗИТЫ СТОРОН", ""),
    ]

    for title_text, body in sections:
        p = doc.add_paragraph()
        run = p.add_run(title_text)
        run.bold = True
        doc.add_paragraph(body)

    table = doc.add_table(rows=2, cols=2)
    table.style = 'Table Grid'

    cell = table.cell(0, 0)
    cell.text = (
        f"ЗАКАЗЧИК:\n{company.name}\n"
        f"ИНН: {company.inn or '—'}\n"
        f"КПП: {company.kpp or '—'}\n"
        f"ОГРН: {company.ogrn or '—'}\n"
        f"Адрес: {company.website or '—'}\n"
        f"Тел: {company.phone or '—'}\n"
        f"Email: {company.email or '—'}"
    )

    cell = table.cell(0, 1)
    if broker:
        cell.text = (
            f"ИСПОЛНИТЕЛЬ:\n{broker.name}\n"
            f"ИНН: {broker.inn or '—'}\n"
            f"КПП: {broker.kpp or '—'}\n"
            f"ОГРН: {broker.ogrn or '—'}\n"
            f"Адрес: {broker.address or '—'}\n"
            f"Банк: {broker.bank_name or '—'}\n"
            f"Р/с: {broker.bank_account or '—'}\n"
            f"К/с: {broker.bank_corr or '—'}\n"
            f"БИК: {broker.bank_bik or '—'}"
        )
    else:
        cell.text = "ИСПОЛНИТЕЛЬ:\n(не выбран)"

    doc.add_paragraph()
    doc.add_paragraph("Подписи сторон:")
    doc.add_paragraph("\nЗаказчик: ______________________ / _________________ /")
    doc.add_paragraph("\nИсполнитель: ___________________ / _________________ /")

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer


def generate_contract_pdf(deal):
    """Генерирует договор в формате .pdf."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=20 * mm, bottomMargin=20 * mm)

    font_name = _register_fonts()
    styles = _get_styles(font_name)
    normal = styles['normal']
    title_style = styles['title']
    section_style = styles['section']

    story = []

    story.append(Paragraph(f"ДОГОВОР № {deal.contract_number or '___'}", title_style))
    story.append(Paragraph("на оказание брокерских услуг", title_style))
    date_str = deal.contract_date.strftime('%d.%m.%Y') if deal.contract_date else '«___» __________ 20__ г.'
    story.append(Paragraph(f"г. ______________ &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; {date_str}", normal))
    story.append(Spacer(1, 10))

    company = deal.company
    broker = deal.broker

    story.append(Paragraph(
        f"{company.name}, именуемое в дальнейшем «Заказчик», в лице ______________________, "
        f"действующего на основании Устава, с одной стороны, и "
        f"{broker.name if broker else '_________________________'}, именуемое в дальнейшем «Исполнитель», "
        f"в лице {broker.director if broker and broker.director else '______________________'}, "
        f"действующего на основании Устава, с другой стороны, заключили настоящий Договор о нижеследующем:",
        normal
    ))
    story.append(Spacer(1, 10))

    sections = [
        ("1. ПРЕДМЕТ ДОГОВОРА",
         f"1.1. Исполнитель обязуется оказать Заказчику услуги по таможенному оформлению "
         f"(вид работы: {deal.get_work_type_display()}), а Заказчик обязуется принять и оплатить эти услуги.<br/>"
         f"1.2. Стоимость услуг по настоящему Договору составляет {deal.amount} ₽."),
        ("2. ПРАВА И ОБЯЗАННОСТИ СТОРОН",
         "2.1. Исполнитель обязуется оказать услуги качественно и в срок.<br/>"
         "2.2. Заказчик обязуется предоставить все необходимые документы и оплатить услуги."),
        ("3. СТОИМОСТЬ И ПОРЯДОК РАСЧЁТОВ",
         f"3.1. Общая стоимость услуг — {deal.amount} ₽.<br/>"
         "3.2. Оплата производится путём перечисления денежных средств на расчётный счёт Исполнителя."),
        ("4. РЕКВИЗИТЫ СТОРОН", ""),
    ]

    for title_text, body in sections:
        story.append(Paragraph(title_text, section_style))
        if body:
            story.append(Paragraph(body, normal))
        story.append(Spacer(1, 8))

    story.append(Paragraph("ЗАКАЗЧИК:", section_style))
    story.append(Paragraph(
        f"{company.name}<br/>"
        f"ИНН: {company.inn or '—'}, КПП: {company.kpp or '—'}<br/>"
        f"ОГРН: {company.ogrn or '—'}<br/>"
        f"Тел: {company.phone or '—'}, Email: {company.email or '—'}",
        normal
    ))
    story.append(Spacer(1, 10))
    story.append(Paragraph("ИСПОЛНИТЕЛЬ:", section_style))
    if broker:
        story.append(Paragraph(
            f"{broker.name}<br/>"
            f"ИНН: {broker.inn or '—'}, КПП: {broker.kpp or '—'}<br/>"
            f"ОГРН: {broker.ogrn or '—'}<br/>"
            f"Адрес: {broker.address or '—'}<br/>"
            f"Банк: {broker.bank_name or '—'}<br/>"
            f"Р/с: {broker.bank_account or '—'}, К/с: {broker.bank_corr or '—'}, БИК: {broker.bank_bik or '—'}",
            normal
        ))
    else:
        story.append(Paragraph("(не выбран)", normal))

    story.append(Spacer(1, 20))
    story.append(Paragraph("Подписи сторон:", normal))
    story.append(Spacer(1, 20))
    story.append(Paragraph("Заказчик: ______________________ / _________________ /", normal))
    story.append(Spacer(1, 10))
    story.append(Paragraph("Исполнитель: ___________________ / _________________ /", normal))

    doc.build(story)
    buffer.seek(0)
    return buffer


# ============================================================
#  КОММЕРЧЕСКИЙ ИНВОЙС
# ============================================================
def generate_invoice_pdf(deal):
    """Генерирует коммерческий инвойс в формате PDF."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm)

    font_name = _register_fonts()
    styles = _get_styles(font_name)
    normal = styles['normal']
    title_style = styles['title']
    section_style = styles['section']

    story = []

    story.append(Paragraph(f"COMMERCIAL INVOICE / КОММЕРЧЕСКИЙ ИНВОЙС № {deal.index}", title_style))
    story.append(Paragraph(f"Дата: {deal.created_at.strftime('%d.%m.%Y')}", normal))
    story.append(Spacer(1, 10))

    company = deal.company

    # Продавец / Покупатель
    data = [
        [Paragraph("<b>Продавец (Seller):</b>", normal),
         Paragraph("<b>Покупатель (Buyer):</b>", normal)],
        [Paragraph(f"{company.name}<br/>"
                   f"ИНН: {company.inn or '—'}<br/>"
                   f"КПП: {company.kpp or '—'}<br/>"
                   f"ОГРН: {company.ogrn or '—'}<br/>"
                   f"Тел: {company.phone or '—'}<br/>"
                   f"Email: {company.email or '—'}", normal),
         Paragraph("____________________________________<br/>"
                   "____________________________________<br/>"
                   "____________________________________<br/>"
                   "(Заполняется клиентом)", normal)]
    ]
    t = Table(data, colWidths=[90 * mm, 90 * mm])
    t.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1, colors.black),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(t)
    story.append(Spacer(1, 15))

    # Товары
    item_data = [
        ["№", "Наименование / Description", "Кол-во", "Цена (₽)", "Сумма (₽)"],
        ["1", deal.title, "1", f"{deal.amount}", f"{deal.amount}"],
    ]
    t_items = Table(item_data, colWidths=[10 * mm, 90 * mm, 20 * mm, 30 * mm, 30 * mm])
    t_items.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),
        ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(t_items)

    story.append(Spacer(1, 15))
    story.append(Paragraph(f"<b>Итого к оплате: {deal.amount} ₽</b>", title_style))
    story.append(Spacer(1, 5))
    if deal.dt_number:
        story.append(Paragraph(f"Номер ДТ: {deal.dt_number}", normal))
    if deal.invoice_number:
        story.append(Paragraph(f"Номер счёта: {deal.invoice_number}", normal))

    doc.build(story)
    buffer.seek(0)
    return buffer