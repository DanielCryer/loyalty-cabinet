"""Публичная часть сайта."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from ..forms import FeedbackForm
from ..models import (
    FAQ,
    Level,
    News,
    ParticipantProfile,
    Promotion,
    Purchase,
    Reward,
    RewardCategory,
)
from ..services import log_action, site_settings


def _crumbs(*items):
    return [(title, url) for title, url in items]


def home(request):
    rewards = Reward.objects.filter(is_active=True, stock__gt=0).select_related("category")[:6]
    news = News.objects.filter(is_published=True)[:3]
    promotions = Promotion.objects.filter(is_active=True)[:3]
    stats = {
        "participants": ParticipantProfile.objects.count(),
        "rewards": Reward.objects.filter(is_active=True).count(),
        "purchases": Purchase.objects.filter(status=Purchase.Status.CONFIRMED).count(),
    }
    return render(
        request,
        "public/home.html",
        {"rewards": rewards, "news": news, "promotions": promotions, "stats": stats, "crumbs": []},
    )


def about(request):
    return render(request, "public/about.html", {"crumbs": _crumbs(("О программе", None))})


def how_it_works(request):
    return render(
        request,
        "public/how_it_works.html",
        {"crumbs": _crumbs(("Как участвовать", None))},
    )


def levels(request):
    return render(
        request,
        "public/levels.html",
        {"levels": Level.objects.all(), "crumbs": _crumbs(("Уровни", None))},
    )


def rewards(request):
    category = request.GET.get("category", "").strip()
    query = request.GET.get("q", "").strip()
    qs = Reward.objects.filter(is_active=True).select_related("category")
    if category:
        qs = qs.filter(category__slug=category)
    if query:
        qs = qs.filter(Q(name__icontains=query) | Q(description__icontains=query))
    return render(
        request,
        "public/rewards.html",
        {
            "rewards": qs,
            "categories": RewardCategory.objects.all(),
            "active_category": category,
            "query": query,
            "crumbs": _crumbs(("Награды", None)),
        },
    )


def promotions(request):
    items = Promotion.objects.filter(is_active=True)
    return render(
        request,
        "public/promotions.html",
        {"promotions": items, "crumbs": _crumbs(("Акции", None))},
    )


def news_list(request):
    qs = News.objects.filter(is_published=True)
    page = Paginator(qs, 6).get_page(request.GET.get("page"))
    return render(
        request,
        "public/news_list.html",
        {"page_obj": page, "crumbs": _crumbs(("Новости", None))},
    )


def news_detail(request, slug):
    article = get_object_or_404(News, slug=slug, is_published=True)
    return render(
        request,
        "public/news_detail.html",
        {"article": article, "crumbs": _crumbs(("Новости", "/news/"), (article.title, None))},
    )


def faq(request):
    return render(
        request,
        "public/faq.html",
        {"items": FAQ.objects.filter(is_published=True), "crumbs": _crumbs(("FAQ", None))},
    )


def contacts(request):
    return render(
        request,
        "public/contacts.html",
        {"site": site_settings(), "crumbs": _crumbs(("Контакты", None))},
    )


@require_http_methods(["GET", "POST"])
def feedback(request):
    initial = {}
    if request.user.is_authenticated:
        initial = {
            "name": request.user.full_name,
            "email": request.user.email,
            "phone": request.user.phone,
        }
    form = FeedbackForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if request.user.is_authenticated:
            obj.user = request.user
        obj.save()
        log_action(
            request.user,
            "Отправлено обращение",
            "Feedback",
            obj.pk,
            ip=request.META.get("REMOTE_ADDR"),
        )
        messages.success(request, "Спасибо! Обращение отправлено, менеджер свяжется с вами.")
        return redirect("loyalty:feedback")
    return render(
        request,
        "public/feedback.html",
        {"form": form, "crumbs": _crumbs(("Обратная связь", None))},
    )


def privacy(request):
    return render(
        request,
        "public/privacy.html",
        {"crumbs": _crumbs(("Политика обработки данных", None))},
    )


def help_page(request):
    return render(request, "public/help.html", {"crumbs": _crumbs(("Справка", None))})
