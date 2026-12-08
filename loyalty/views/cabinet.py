"""Личный кабинет участника."""

from datetime import datetime

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from ..decorators import participant_required
from ..forms import FeedbackForm, ProfileForm
from ..models import (
    Feedback,
    ParticipantProfile,
    PointTransaction,
    RedemptionRequest,
    Reward,
    RewardCategory,
)
from ..services import create_redemption, log_action
from .exports import build_certificate, build_points_statement


def _profile(request) -> ParticipantProfile:
    return get_object_or_404(
        ParticipantProfile.objects.select_related("user", "level"),
        user=request.user,
    )


@participant_required
def dashboard(request):
    profile = _profile(request)
    transactions = profile.transactions.all()[:5]
    rewards = Reward.objects.filter(is_active=True, stock__gt=0).select_related("category")[:4]
    requests = profile.requests.select_related("reward")[:3]
    return render(
        request,
        "cabinet/dashboard.html",
        {
            "profile": profile,
            "transactions": transactions,
            "rewards": rewards,
            "requests": requests,
            "crumbs": [("Личный кабинет", None)],
        },
    )


@participant_required
def history(request):
    profile = _profile(request)
    qs = profile.transactions.all()
    tx_type = request.GET.get("type", "").strip()
    date_from = request.GET.get("from", "").strip()
    date_to = request.GET.get("to", "").strip()
    if tx_type:
        qs = qs.filter(type=tx_type)
    for value, lookup in (
        (date_from, "created_at__date__gte"),
        (date_to, "created_at__date__lte"),
    ):
        if value:
            try:
                datetime.strptime(value, "%Y-%m-%d")
                qs = qs.filter(**{lookup: value})
            except ValueError:
                messages.warning(request, "Дата указана в неверном формате.")
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "cabinet/history.html",
        {
            "profile": profile,
            "page_obj": page,
            "types": PointTransaction.Type.choices,
            "active_type": tx_type,
            "date_from": date_from,
            "date_to": date_to,
            "crumbs": [("Личный кабинет", "/cabinet/"), ("История баллов", None)],
        },
    )


@participant_required
def rewards(request):
    profile = _profile(request)
    category = request.GET.get("category", "").strip()
    query = request.GET.get("q", "").strip()
    qs = Reward.objects.filter(is_active=True).select_related("category")
    if category:
        qs = qs.filter(category__slug=category)
    if query:
        qs = qs.filter(Q(name__icontains=query) | Q(description__icontains=query))
    return render(
        request,
        "cabinet/rewards.html",
        {
            "profile": profile,
            "rewards": qs,
            "categories": RewardCategory.objects.all(),
            "active_category": category,
            "query": query,
            "crumbs": [("Личный кабинет", "/cabinet/"), ("Каталог наград", None)],
        },
    )


@participant_required
@require_http_methods(["GET", "POST"])
def request_reward(request, pk):
    profile = _profile(request)
    reward = get_object_or_404(Reward, pk=pk, is_active=True)
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    comment = (request.POST.get("comment") or "").strip()[:255]
    error = ""
    if request.method == "POST":
        try:
            create_redemption(profile, reward, comment, request.user)
        except ValidationError as exc:
            error = exc.messages[0]
            messages.error(request, error)
        else:
            messages.success(
                request,
                f"Заявка на «{reward.name}» создана. Ожидайте решения менеджера.",
            )
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect("loyalty:cabinet_rewards")
    return render(
        request,
        "cabinet/reward_confirm.html",
        {
            "profile": profile,
            "reward": reward,
            "next": next_url,
            "comment": comment,
            "error": error,
            "crumbs": [
                ("Личный кабинет", "/cabinet/"),
                ("Каталог наград", "/cabinet/rewards/"),
                ("Подтверждение", None),
            ],
        },
    )


@participant_required
def requests_list(request):
    profile = _profile(request)
    qs = profile.requests.select_related("reward", "reward__category")
    status = request.GET.get("status", "").strip()
    if status:
        qs = qs.filter(status=status)
    page = Paginator(qs, 15).get_page(request.GET.get("page"))
    return render(
        request,
        "cabinet/requests.html",
        {
            "profile": profile,
            "page_obj": page,
            "statuses": RedemptionRequest.Status.choices,
            "active_status": status,
            "crumbs": [("Личный кабинет", "/cabinet/"), ("Мои заявки", None)],
        },
    )


@participant_required
@require_http_methods(["GET", "POST"])
def profile_view(request):
    profile = _profile(request)
    form = ProfileForm(request.POST or None, request.FILES or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Профиль обновлён.")
        return redirect("loyalty:cabinet_profile")
    return render(
        request,
        "cabinet/profile.html",
        {
            "profile": profile,
            "form": form,
            "crumbs": [("Личный кабинет", "/cabinet/"), ("Профиль", None)],
        },
    )


@participant_required
def notifications(request):
    qs = request.user.notifications.all()
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "cabinet/notifications.html",
        {"page_obj": page, "crumbs": [("Личный кабинет", "/cabinet/"), ("Уведомления", None)]},
    )


@participant_required
@require_POST
def mark_notifications_read(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    messages.success(request, "Все уведомления отмечены прочитанными.")
    return redirect("loyalty:cabinet_notifications")


@participant_required
@require_http_methods(["GET", "POST"])
def support(request):
    profile = _profile(request)
    initial = {
        "name": profile.user.full_name,
        "email": profile.user.email,
        "phone": profile.user.phone,
    }
    form = FeedbackForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.user = request.user
        obj.save()
        log_action(
            request.user,
            "Обращение из кабинета",
            "Feedback",
            obj.pk,
            ip=request.META.get("REMOTE_ADDR"),
        )
        messages.success(
            request,
            "Обращение отправлено. Статус и ответ появятся в разделе «Мои обращения».",
        )
        return redirect("loyalty:cabinet_support")
    appeals = Feedback.objects.filter(user=request.user).order_by("-created_at")[:10]
    return render(
        request,
        "cabinet/support.html",
        {
            "form": form,
            "profile": profile,
            "appeals": appeals,
            "crumbs": [("Личный кабинет", "/cabinet/"), ("Поддержка", None)],
        },
    )


@participant_required
def export_points(request):
    profile = _profile(request)
    return build_points_statement(profile)


@participant_required
def export_certificate(request):
    profile = _profile(request)
    return build_certificate(profile)
