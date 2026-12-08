"""Ограничение навигации сотрудников панелью управления."""

from django.shortcuts import redirect

from .models import User

COMMON_PREFIXES = (
    "/manage/",
    "/logout/",
    "/after-login/",
    "/static/",
    "/media/",
)
ADMIN_PREFIX = "/admin/"


class StaffManageOnlyMiddleware:
    """Manager и admin после входа работают только в панели управления."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if not user.is_authenticated or user.role not in (
            User.Role.MANAGER,
            User.Role.ADMIN,
        ):
            return self.get_response(request)
        path = request.path_info
        if path.startswith(COMMON_PREFIXES):
            return self.get_response(request)
        if path.startswith(ADMIN_PREFIX) and user.role == User.Role.ADMIN:
            return self.get_response(request)
        return redirect("loyalty:manage_dashboard")
