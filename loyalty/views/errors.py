"""Страницы ошибок."""

from django.shortcuts import render


def handler403(request, exception=None):
    return render(request, "errors/403.html", {"crumbs": [("Доступ запрещён", None)]}, status=403)


def handler404(request, exception=None):
    return render(
        request,
        "errors/404.html",
        {"crumbs": [("Страница не найдена", None)]},
        status=404,
    )


def handler500(request):
    return render(request, "errors/500.html", {"crumbs": [("Ошибка сервера", None)]}, status=500)
