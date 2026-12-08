"""Вход, регистрация и выход."""

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods

from ..forms import RegisterForm
from ..models import Level, ParticipantProfile, User
from ..services import log_action, notify, site_settings


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("loyalty:cabinet_dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        level = Level.objects.order_by("min_spent").first()
        profile = ParticipantProfile.objects.create(
            user=user,
            level=level,
            consent_pd=True,
        )
        settings_obj = site_settings()
        if settings_obj.welcome_bonus:
            from ..services import add_bonus

            add_bonus(profile, settings_obj.welcome_bonus, "Приветственный бонус", user)
        notify(user, "Добро пожаловать!", "Карта лояльности создана. Начинайте копить баллы.")
        log_action(
            user,
            "Регистрация участника",
            "ParticipantProfile",
            profile.pk,
            ip=request.META.get("REMOTE_ADDR"),
        )
        login(request, user)
        messages.success(
            request,
            f"Добро пожаловать, {user.first_name or user.username}! "
            f"Карта {profile.card_number} создана.",
        )
        return redirect("loyalty:cabinet_dashboard")
    return render(request, "auth/register.html", {"form": form, "crumbs": [("Регистрация", None)]})


@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect("loyalty:after_login")
    error = ""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is None:
            error = "Неверный логин или пароль."
        elif not user.is_active:
            error = "Учётная запись заблокирована."
        else:
            login(request, user)
            log_action(user, "Вход в систему", ip=request.META.get("REMOTE_ADDR"))
            if user.role in (User.Role.MANAGER, User.Role.ADMIN):
                return redirect("loyalty:manage_dashboard")
            next_url = request.GET.get("next") or request.POST.get("next")
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect("loyalty:after_login")
    return render(request, "auth/login.html", {"error": error, "crumbs": [("Вход", None)]})


def after_login(request):
    if not request.user.is_authenticated:
        return redirect("loyalty:login")
    if request.user.role in (User.Role.MANAGER, User.Role.ADMIN):
        return redirect("loyalty:manage_dashboard")
    return redirect("loyalty:cabinet_dashboard")


def logout_view(request):
    if request.user.is_authenticated:
        log_action(request.user, "Выход из системы", ip=request.META.get("REMOTE_ADDR"))
    logout(request)
    messages.info(request, "Вы вышли из системы.")
    return redirect("loyalty:home")
