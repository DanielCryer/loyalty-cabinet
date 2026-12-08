"""Проверки ролей для представлений."""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .models import User


def role_required(*roles):
    """Разрешать доступ только указанным ролям.

    Анонимных пользователей перенаправлять на страницу входа.
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if request.user.role not in roles:
                raise PermissionDenied("Недостаточно прав для этого раздела.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


manager_required = role_required(User.Role.MANAGER, User.Role.ADMIN)
admin_required = role_required(User.Role.ADMIN)
participant_required = role_required(User.Role.PARTICIPANT)
