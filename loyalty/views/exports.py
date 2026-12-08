"""Формирование XLSX- и DOCX-документов."""

from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, Cm
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..models import ParticipantProfile, Purchase, RedemptionRequest
from ..services import site_settings

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(color="FFFFFF", bold=True)
THIN = Side(style="thin", color="B0B7C3")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _style_sheet(ws, widths):
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "A2"


def _file_response(wb, filename):
    stream = BytesIO()
    wb.save(stream)
    content_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if filename.lower().endswith(".docx")
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response = HttpResponse(stream.getvalue(), content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def build_points_statement(profile: ParticipantProfile):
    """Справка участника о движении баллов."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Баллы"
    ws.append(["Дата", "Операция", "Основание", "Баллы", "Баланс после"])
    for tx in profile.transactions.order_by("created_at"):
        ws.append(
            [
                timezone.localtime(tx.created_at).strftime("%d.%m.%Y %H:%M"),
                tx.get_type_display(),
                tx.reason,
                tx.points,
                tx.balance_after,
            ]
        )
    _style_sheet(ws, [20, 18, 46, 12, 14])
    ws.append([])
    ws.append(["Участник", profile.user.full_name])
    ws.append(["Карта", profile.card_number])
    ws.append(["Текущий баланс", profile.points_balance])
    ws.append(["Дата формирования", timezone.localtime().strftime("%d.%m.%Y %H:%M")])
    return _file_response(wb, f"points_{profile.card_number}.xlsx")


def build_purchases_report(user=None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Покупки"
    ws.append(["Дата", "Чек", "Участник", "Карта", "Сумма", "Списано", "Баллы", "Статус"])
    for purchase in Purchase.objects.select_related("participant__user").order_by("-purchased_at"):
        ws.append(
            [
                timezone.localtime(purchase.purchased_at).strftime("%d.%m.%Y %H:%M"),
                purchase.receipt_number,
                purchase.participant.user.full_name,
                purchase.participant.card_number,
                float(purchase.amount),
                purchase.points_spent,
                purchase.points_accrued,
                purchase.get_status_display(),
            ]
        )
    _style_sheet(ws, [18, 16, 30, 14, 14, 12, 10, 14])
    return _file_response(wb, "purchases.xlsx")


def build_requests_report():
    wb = Workbook()
    ws = wb.active
    ws.title = "Заявки"
    ws.append(
        ["Дата", "Участник", "Карта", "Награда", "Баллы", "Статус", "Менеджер", "Комментарий"]
    )
    for request_obj in RedemptionRequest.objects.select_related(
        "participant__user",
        "reward",
        "processed_by",
    ):
        ws.append(
            [
                timezone.localtime(request_obj.created_at).strftime("%d.%m.%Y %H:%M"),
                request_obj.participant.user.full_name,
                request_obj.participant.card_number,
                request_obj.reward.name,
                request_obj.points_spent,
                request_obj.get_status_display(),
                request_obj.processed_by.full_name if request_obj.processed_by else "",
                request_obj.manager_comment,
            ]
        )
    _style_sheet(ws, [18, 30, 14, 30, 10, 14, 24, 40])
    return _file_response(wb, "requests.xlsx")


def build_summary_report():
    """Сводный отчёт по программе: участники, покупки, баллы, заявки."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Сводка"
    ws.append(["Показатель", "Значение"])
    confirmed = Purchase.objects.filter(status=Purchase.Status.CONFIRMED)
    rows = [
        ("Участников", ParticipantProfile.objects.count()),
        ("Покупок", confirmed.count()),
        ("Сумма покупок, ₽", float(sum(p.amount for p in confirmed))),
        ("Начислено баллов", sum(p.points_accrued for p in confirmed)),
        ("Заявок всего", RedemptionRequest.objects.count()),
        (
            "Заявок новых",
            RedemptionRequest.objects.filter(status=RedemptionRequest.Status.NEW).count(),
        ),
        (
            "Заявок одобрено",
            RedemptionRequest.objects.filter(status=RedemptionRequest.Status.APPROVED).count(),
        ),
    ]
    for row in rows:
        ws.append(list(row))
    _style_sheet(ws, [34, 22])
    return _file_response(wb, "summary.xlsx")


def build_certificate(profile: ParticipantProfile):
    """Сертификат участника в DOCX."""
    settings_obj = site_settings()
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2)

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(14)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(settings_obj.store_name)
    run.bold = True
    run.font.size = Pt(20)

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_run = subtitle.add_run("СЕРТИФИКАТ УЧАСТНИКА ПРОГРАММЫ ЛОЯЛЬНОСТИ")
    sub_run.bold = True
    sub_run.font.size = Pt(16)

    doc.add_paragraph()
    intro = doc.add_paragraph("Настоящий сертификат подтверждает, что")
    intro.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name = doc.add_paragraph()
    name.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_run = name.add_run(profile.user.full_name)
    name_run.bold = True
    name_run.font.size = Pt(18)

    body = doc.add_paragraph(
        f"является участником программы лояльности с картой № {profile.card_number}. "
        f"Текущий уровень — «{profile.level.name if profile.level else '—'}», "
        f"баланс баллов — {profile.points_balance}."
    )
    body.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    doc.add_paragraph()
    benefits = doc.add_paragraph(
        "Сертификат даёт право получать награды каталога, участвовать в акциях "
        "и пользоваться привилегиями своего уровня."
    )
    benefits.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    doc.add_paragraph()
    date_para = doc.add_paragraph(f"Дата выдачи: {timezone.localdate().strftime('%d.%m.%Y')}")
    date_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    sign = doc.add_paragraph("Подпись менеджера программы: ______________________")
    sign.alignment = WD_ALIGN_PARAGRAPH.LEFT

    footer = doc.add_paragraph()
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer_run = footer.add_run(
        f"{settings_obj.store_name} · {settings_obj.phone} · {settings_obj.email}\n"
        "Документ сформирован автоматически в личном кабинете."
    )
    footer_run.font.size = Pt(10)
    footer_run.italic = True

    return _file_response(doc, f"certificate_{profile.card_number}.docx")
