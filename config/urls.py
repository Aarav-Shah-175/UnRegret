"""Root URL configuration for UnRegret."""

from django.contrib import admin
from django.urls import path

from config.views import favicon_view, health_view, home_view

urlpatterns = [
    path("", home_view, name="home"),
    path("health/", health_view, name="health"),
    path("favicon.ico", favicon_view, name="favicon"),
    path("admin/", admin.site.urls),
]
