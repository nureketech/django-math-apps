from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "ТүсінМат — әкімші панелі"
admin.site.site_title = "ТүсінМат"
admin.site.index_title = "Басқару"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
]
