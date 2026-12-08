"""Корневые маршруты проекта."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve


def serve_media(request, path):
    """Отдаёт загруженные файлы, когда WhiteNoise обслуживает только статику."""
    return serve(request, path, document_root=settings.MEDIA_ROOT)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("loyalty.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve_media)]

handler403 = "loyalty.views.errors.handler403"
handler404 = "loyalty.views.errors.handler404"
handler500 = "loyalty.views.errors.handler500"

admin.site.site_header = "Программа лояльности — администрирование"
admin.site.site_title = "Программа лояльности"
admin.site.index_title = "Служебные справочники"
