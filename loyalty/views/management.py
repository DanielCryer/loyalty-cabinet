"""Панель менеджера и администратора."""

from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from ..decorators import admin_required, manager_required
from ..forms import (
    BonusForm,
    CSVUploadForm,
    FAQForm,
    LevelForm,
    ManagerResponseForm,
    NewsForm,
    NotificationForm,
    PromotionForm,
    PurchaseForm,
    RewardForm,
    StoreSettingsForm,
)
from ..models import (
    FAQ,
    AuditLog,
    Feedback,
    Level,
    News,
    Notification,
    ParticipantProfile,
    Promotion,
    Purchase,
    RedemptionRequest,
    Reward,
    RewardCategory,
    User,
)
from ..services import (
    accrue_for_purchase,
    add_bonus,
    approve_redemption,
    cancel_redemption,
    import_purchases_csv,
    issue_redemption,
    log_action,
    notify,
    reject_redemption,
    reverse_purchase,
    site_settings,
)
from .exports import build_purchases_report, build_requests_report, build_summary_report


def _manage_crumbs(*items):
    return [("Панель управления", "/manage/")] + list(items)


@manager_required
def dashboard(request):
    confirmed = Purchase.objects.filter(status=Purchase.Status.CONFIRMED)
    totals = confirmed.aggregate(amount=Sum("amount"), points=Sum("points_accrued"))
    now = timezone.now()
    months = []
    for offset in range(5, -1, -1):
        start = (now.replace(day=1) - timedelta(days=offset * 30)).replace(day=1)
        end = (start + timedelta(days=32)).replace(day=1)
        value = (
            confirmed.filter(
                purchased_at__gte=start,
                purchased_at__lt=end,
            ).aggregate(v=Sum("amount"))["v"]
            or 0
        )
        months.append({"label": start.strftime("%m.%Y"), "value": float(value)})
    max_value = max([m["value"] for m in months] + [1])
    for month in months:
        month["height"] = int(month["value"] / max_value * 100)

    context = {
        "participants_count": ParticipantProfile.objects.count(),
        "purchases_count": confirmed.count(),
        "purchases_amount": totals["amount"] or 0,
        "points_issued": totals["points"] or 0,
        "new_requests": RedemptionRequest.objects.filter(
            status=RedemptionRequest.Status.NEW
        ).count(),
        "new_feedback": Feedback.objects.filter(status=Feedback.Status.NEW).count(),
        "recent_requests": RedemptionRequest.objects.select_related(
            "participant__user",
            "reward",
        )[:6],
        "recent_purchases": confirmed.select_related("participant__user")[:6],
        "months": months,
        "crumbs": _manage_crumbs(),
    }
    return render(request, "management/dashboard.html", context)


@manager_required
def participants(request):
    query = request.GET.get("q", "").strip()
    level_id = request.GET.get("level", "").strip()
    qs = ParticipantProfile.objects.select_related("user", "level")
    if query:
        qs = qs.filter(
            Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__email__icontains=query)
            | Q(card_number__icontains=query)
        )
    if level_id:
        qs = qs.filter(level_id=level_id)
    page = Paginator(
        qs.order_by("user__last_name", "user__first_name"),
        20,
    ).get_page(request.GET.get("page"))
    return render(
        request,
        "management/participants.html",
        {
            "page_obj": page,
            "levels": Level.objects.all(),
            "query": query,
            "active_level": level_id,
            "crumbs": _manage_crumbs(("Участники", None)),
        },
    )


@manager_required
def participant_detail(request, pk):
    profile = get_object_or_404(ParticipantProfile.objects.select_related("user", "level"), pk=pk)
    bonus_form = BonusForm(request.POST or None)
    if request.method == "POST" and bonus_form.is_valid():
        try:
            add_bonus(
                profile,
                bonus_form.cleaned_data["points"],
                bonus_form.cleaned_data["reason"],
                request.user,
            )
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, "Бонус начислен.")
            return redirect("loyalty:manage_participant", pk=profile.pk)
    return render(
        request,
        "management/participant_detail.html",
        {
            "profile": profile,
            "purchases": profile.purchases.select_related("created_by")[:20],
            "transactions": profile.transactions.all()[:20],
            "requests": profile.requests.select_related("reward")[:10],
            "bonus_form": bonus_form,
            "crumbs": _manage_crumbs(
                ("Участники", "/manage/participants/"),
                (profile.user.full_name, None),
            ),
        },
    )


@manager_required
def purchases(request):
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    qs = Purchase.objects.select_related("participant__user")
    if query:
        qs = qs.filter(
            Q(receipt_number__icontains=query)
            | Q(participant__user__last_name__icontains=query)
            | Q(participant__card_number__icontains=query)
        )
    if status:
        qs = qs.filter(status=status)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "management/purchases.html",
        {
            "page_obj": page,
            "query": query,
            "active_status": status,
            "statuses": Purchase.Status.choices,
            "crumbs": _manage_crumbs(("Покупки", None)),
        },
    )


@manager_required
@require_http_methods(["GET", "POST"])
def purchase_create(request):
    form = PurchaseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                purchase = form.save(commit=False)
                purchase.created_by = request.user
                purchase.save()
                points = accrue_for_purchase(purchase, request.user)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, f"Покупка сохранена, начислено {points} баллов.")
            return redirect("loyalty:manage_purchases")
    return render(
        request,
        "management/purchase_form.html",
        {
            "form": form,
            "max_spend_percent": site_settings().max_spend_percent,
            "title": "Новая покупка",
            "crumbs": _manage_crumbs(
                ("Покупки", "/manage/purchases/"),
                ("Новая покупка", None),
            ),
        },
    )


@manager_required
@require_POST
def purchase_cancel(request, pk):
    purchase = get_object_or_404(Purchase, pk=pk)
    try:
        reverse_purchase(purchase, request.user)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        profile = ParticipantProfile.objects.get(pk=purchase.participant_id)
        if profile.points_balance < 0:
            messages.warning(
                request,
                f"Покупка отменена, но баланс участника ушёл в минус: "
                f"{profile.points_balance} баллов (отрицательный баланс).",
            )
        else:
            messages.success(request, "Покупка отменена, баллы сторнированы.")
    return redirect("loyalty:manage_purchases")


@manager_required
@require_http_methods(["GET", "POST"])
def purchase_import(request):
    form = CSVUploadForm(request.POST or None, request.FILES or None)
    result = None
    if request.method == "POST" and form.is_valid():
        try:
            created, errors = import_purchases_csv(request.FILES["file"], request.user)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            result = {"created": created, "errors": errors}
            if created:
                messages.success(request, f"Импортировано покупок: {created}.")
            if errors:
                messages.warning(request, f"Строк с ошибками: {len(errors)}.")
    return render(
        request,
        "management/purchase_import.html",
        {
            "form": form,
            "result": result,
            "crumbs": _manage_crumbs(
                ("Покупки", "/manage/purchases/"),
                ("Импорт CSV", None),
            ),
        },
    )


@manager_required
def rewards_manage(request):
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    qs = Reward.objects.select_related("category")
    if query:
        qs = qs.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if category:
        qs = qs.filter(category__slug=category)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "management/rewards.html",
        {
            "page_obj": page,
            "categories": RewardCategory.objects.all(),
            "query": query,
            "active_category": category,
            "crumbs": _manage_crumbs(("Награды", None)),
        },
    )


@manager_required
@require_http_methods(["GET", "POST"])
def reward_form(request, pk=None):
    instance = get_object_or_404(Reward, pk=pk) if pk else None
    form = RewardForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Награда сохранена.")
        return redirect("loyalty:manage_rewards")
    return render(
        request,
        "management/form.html",
        {
            "form": form,
            "title": "Редактирование награды" if instance else "Новая награда",
            "crumbs": _manage_crumbs(("Награды", "/manage/rewards/"), ("Форма", None)),
        },
    )


@manager_required
def requests_manage(request):
    status = request.GET.get("status", "").strip()
    qs = RedemptionRequest.objects.select_related("participant__user", "reward", "processed_by")
    if status:
        qs = qs.filter(status=status)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "management/requests.html",
        {
            "page_obj": page,
            "statuses": RedemptionRequest.Status.choices,
            "active_status": status,
            "crumbs": _manage_crumbs(("Заявки", None)),
        },
    )


@manager_required
@require_POST
def request_action(request, pk, action):
    request_obj = get_object_or_404(RedemptionRequest, pk=pk)
    comment = request.POST.get("comment", "").strip()
    handlers = {
        "approve": approve_redemption,
        "reject": reject_redemption,
        "issue": issue_redemption,
        "cancel": cancel_redemption,
    }
    handler = handlers.get(action)
    if handler is None:
        messages.error(request, "Неизвестное действие.")
        return redirect("loyalty:manage_requests")
    try:
        if action in {"reject"}:
            handler(request_obj, request.user, comment)
        else:
            handler(request_obj, request.user)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, "Статус заявки обновлён.")
    return redirect("loyalty:manage_requests")


@manager_required
@require_POST
def requests_bulk(request):
    action = request.POST.get("action", "")
    ids = request.POST.getlist("selected")
    if not ids:
        messages.warning(request, "Выберите хотя бы одну заявку.")
        return redirect("loyalty:manage_requests")
    handlers = {
        "approve": (approve_redemption, RedemptionRequest.Status.NEW),
        "reject": (reject_redemption, RedemptionRequest.Status.NEW),
        "issue": (issue_redemption, RedemptionRequest.Status.APPROVED),
        "cancel": (cancel_redemption, RedemptionRequest.Status.APPROVED),
    }
    handler, required_status = handlers.get(action, (None, None))
    if handler is None:
        messages.error(request, "Неизвестное массовое действие.")
        return redirect("loyalty:manage_requests")
    done, skipped, errors = 0, 0, 0
    for request_obj in RedemptionRequest.objects.filter(pk__in=ids):
        if request_obj.status != required_status:
            skipped += 1
            continue
        try:
            handler(request_obj, request.user)
            done += 1
        except ValidationError:
            errors += 1
    messages.success(request, f"Обработано: {done}. Пропущено: {skipped}. Ошибок: {errors}.")
    return redirect("loyalty:manage_requests")


@manager_required
def content(request):
    query = request.GET.get("q", "").strip()
    news = News.objects.all()
    faq = FAQ.objects.all()
    promotions = Promotion.objects.all()
    if query:
        news = news.filter(Q(title__icontains=query) | Q(body__icontains=query))
        faq = faq.filter(Q(question__icontains=query) | Q(answer__icontains=query))
        promotions = promotions.filter(Q(title__icontains=query) | Q(body__icontains=query))
    return render(
        request,
        "management/content.html",
        {
            "news": news[:20],
            "faq": faq[:20],
            "promotions": promotions[:20],
            "query": query,
            "crumbs": _manage_crumbs(("Контент", None)),
        },
    )


@manager_required
@require_http_methods(["GET", "POST"])
def news_form(request, pk=None):
    instance = get_object_or_404(News, pk=pk) if pk else None
    form = NewsForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if not instance:
            obj.author = request.user
        obj.save()
        messages.success(request, "Новость сохранена.")
        return redirect("loyalty:manage_content")
    return render(
        request,
        "management/form.html",
        {
            "form": form,
            "title": "Новость",
            "crumbs": _manage_crumbs(
                ("Контент", "/manage/content/"),
                ("Новость", None),
            ),
        },
    )


@manager_required
@require_http_methods(["GET", "POST"])
def faq_form(request, pk=None):
    instance = get_object_or_404(FAQ, pk=pk) if pk else None
    form = FAQForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Вопрос сохранён.")
        return redirect("loyalty:manage_content")
    return render(
        request,
        "management/form.html",
        {
            "form": form,
            "title": "Вопрос FAQ",
            "crumbs": _manage_crumbs(
                ("Контент", "/manage/content/"),
                ("FAQ", None),
            ),
        },
    )


@manager_required
@require_http_methods(["GET", "POST"])
def promotion_form(request, pk=None):
    instance = get_object_or_404(Promotion, pk=pk) if pk else None
    form = PromotionForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Акция сохранена.")
        return redirect("loyalty:manage_content")
    return render(
        request,
        "management/form.html",
        {
            "form": form,
            "title": "Акция",
            "crumbs": _manage_crumbs(
                ("Контент", "/manage/content/"),
                ("Акция", None),
            ),
        },
    )


@manager_required
def feedback_list(request):
    status = request.GET.get("status", "").strip()
    qs = Feedback.objects.all()
    if status:
        qs = qs.filter(status=status)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "management/feedback.html",
        {
            "page_obj": page,
            "statuses": Feedback.Status.choices,
            "active_status": status,
            "crumbs": _manage_crumbs(("Обращения", None)),
        },
    )


@manager_required
@require_http_methods(["GET", "POST"])
def feedback_detail(request, pk):
    obj = get_object_or_404(Feedback, pk=pk)
    old_status, old_response = obj.status, obj.response
    form = ManagerResponseForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.processed_by = request.user
        obj.save()
        if obj.user_id and (obj.status != old_status or obj.response != old_response):
            detail = obj.response or f"Новый статус: {obj.get_status_display()}"
            notify(
                obj.user,
                "Ответ на обращение" if obj.response else "Статус обращения",
                f"Обращение «{obj.topic}». {detail}",
                "/cabinet/support/",
            )
        messages.success(request, "Обращение обновлено.")
        return redirect("loyalty:manage_feedback")
    return render(
        request,
        "management/feedback_detail.html",
        {
            "object": obj,
            "form": form,
            "crumbs": _manage_crumbs(
                ("Обращения", "/manage/feedback/"),
                ("Обращение", None),
            ),
        },
    )


@manager_required
def reports(request):
    confirmed = Purchase.objects.filter(status=Purchase.Status.CONFIRMED)
    context = {
        "participants_count": ParticipantProfile.objects.count(),
        "purchases_count": confirmed.count(),
        "purchases_amount": confirmed.aggregate(v=Sum("amount"))["v"] or 0,
        "points_issued": confirmed.aggregate(v=Sum("points_accrued"))["v"] or 0,
        "requests_count": RedemptionRequest.objects.count(),
        "crumbs": _manage_crumbs(("Отчёты", None)),
    }
    return render(request, "management/reports.html", context)


@manager_required
def export_purchases(request):
    return build_purchases_report(request.user)


@manager_required
def export_requests(request):
    return build_requests_report()


@manager_required
def export_summary(request):
    return build_summary_report()


@admin_required
@require_http_methods(["GET", "POST"])
def settings_view(request):
    instance = site_settings()
    form = StoreSettingsForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Настройки сохранены.")
        return redirect("loyalty:manage_settings")
    return render(
        request,
        "management/settings.html",
        {
            "form": form,
            "levels": Level.objects.all(),
            "crumbs": _manage_crumbs(("Настройки", None)),
        },
    )


@admin_required
@require_http_methods(["GET", "POST"])
def level_form(request, pk=None):
    instance = get_object_or_404(Level, pk=pk) if pk else None
    form = LevelForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Уровень сохранён.")
        return redirect("loyalty:manage_settings")
    return render(
        request,
        "management/form.html",
        {
            "form": form,
            "title": "Уровень",
            "crumbs": _manage_crumbs(
                ("Настройки", "/manage/settings/"),
                ("Уровень", None),
            ),
        },
    )


@admin_required
def audit_log(request):
    query = request.GET.get("q", "").strip()
    action = request.GET.get("action", "").strip()
    qs = AuditLog.objects.select_related("user")
    if query:
        qs = qs.filter(
            Q(action__icontains=query)
            | Q(entity__icontains=query)
            | Q(entity_id__icontains=query)
            | Q(user__username__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
        )
    if action:
        qs = qs.filter(action=action)
    page = Paginator(qs.order_by("-created_at", "-pk"), 50).get_page(request.GET.get("page"))
    return render(
        request,
        "management/audit.html",
        {
            "page_obj": page,
            "actions": (
                AuditLog.objects.order_by("action")
                .values_list("action", flat=True)
                .distinct()
            ),
            "query": query,
            "active_action": action,
            "crumbs": _manage_crumbs(("Журнал действий", None)),
        },
    )


@admin_required
@require_http_methods(["GET", "POST"])
def notifications(request):
    form = NotificationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        audience = form.cleaned_data["audience"]
        recipients = User.objects.filter(is_active=True)
        if audience == "participants":
            recipients = recipients.filter(role=User.Role.PARTICIPANT)
        elif audience == "managers":
            recipients = recipients.filter(role=User.Role.MANAGER)
        title = form.cleaned_data["title"]
        message = form.cleaned_data["message"]
        notifications = [
            Notification(user=user, title=title, message=message) for user in recipients
        ]
        Notification.objects.bulk_create(notifications)
        count = len(notifications)
        log_action(
            request.user,
            "Рассылка уведомлений",
            "Notification",
            details=f"{audience}: {count}",
        )
        messages.success(
            request,
            "Уведомления отправлены. "
            f"Количество получателей: {count}.",
        )
        return redirect("loyalty:manage_notifications")
    return render(
        request,
        "management/notifications.html",
        {
            "form": form,
            "crumbs": _manage_crumbs(("Уведомления", None)),
        },
    )
