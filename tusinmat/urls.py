from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

admin.site.site_header = "ТүсінМат — әкімші панелі"
admin.site.site_title = "ТүсінМат"
admin.site.index_title = "Басқару"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
]



def media(request, path):
    """Жүктелген суреттер (MEDIA_ROOT сұраныс кезінде оқылады)."""
    return serve(request, path, document_root=settings.MEDIA_ROOT)


# Хостингте /media/ папкасын веб-сервер береді (README), сонда SERVE_MEDIA=False.
if settings.SERVE_MEDIA:
    urlpatterns += [re_path(r"^media/(?P<path>.*)$", media)]
