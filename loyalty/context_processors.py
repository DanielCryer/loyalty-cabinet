"""Общие данные для всех шаблонов."""

from .models import Notification, StoreSettings, User

MENU = [
    ("loyalty:home", "Главная"),
    ("loyalty:about", "О программе"),
    ("loyalty:how_it_works", "Как участвовать"),
    ("loyalty:levels", "Уровни"),
    ("loyalty:rewards", "Награды"),
    ("loyalty:promotions", "Акции"),
    ("loyalty:news_list", "Новости"),
    ("loyalty:faq", "FAQ"),
    ("loyalty:contacts", "Контакты"),
    ("loyalty:feedback", "Обратная связь"),
    ("loyalty:help", "Справка"),
]


def site_context(request):
    try:
        site = StoreSettings.load()
    except Exception:  # noqa: BLE001 - до миграций шаблон не должен падать
        site = None
    unread = 0
    if request.user.is_authenticated:
        unread = Notification.objects.filter(user=request.user, is_read=False).count()
    return {
        "site": site,
        "menu_items": MENU,
        "unread_notifications": unread,
        "is_manager": (
            request.user.is_authenticated
            and request.user.role in (User.Role.MANAGER, User.Role.ADMIN)
        ),
        "is_admin": request.user.is_authenticated and request.user.role == User.Role.ADMIN,
    }
