"""Root URL configuration for UnRegret."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from config.views import (
    favicon_view,
    health_view,
    home_view,
    skin_allocation_view,
    skin_checkin_view,
    skin_dashboard_view,
    skin_detail_view,
    skin_ledger_view,
    skin_onboarding_view,
    skin_queue_action_view,
    skin_queue_view,
    skin_report_view,
    skin_settings_view,
)

urlpatterns = [
    path("", home_view, name="home"),
    path("", include("accounts.urls")),
    path("", include("ai.urls")),
    path("", include("gmail_sync.urls")),
    path("", include("notifications.urls")),
    path("", include("reports.urls")),
    path("ledger/", include("ledger.urls")),
    path("accounts/", include("allauth.urls")),
    path("health/", health_view, name="health"),
    path("favicon.ico", favicon_view, name="favicon"),
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += [
        path("skin/dashboard/", skin_dashboard_view, name="skin_dashboard"),
        path("skin/onboarding/", skin_onboarding_view, name="skin_onboarding"),
        path("skin/ledger/", skin_ledger_view, name="skin_ledger"),
        path("skin/ledger/<slug:slug>/", skin_detail_view, name="skin_detail"),
        path("skin/checkin/<slug:slug>/", skin_checkin_view, name="skin_checkin"),
        path("skin/queue/", skin_queue_view, name="skin_queue"),
        path("skin/queue/<str:item_id>/action/", skin_queue_action_view, name="skin_queue_action"),
        path("skin/allocation/", skin_allocation_view, name="skin_allocation"),
        path("skin/report/", skin_report_view, name="skin_report"),
        path("skin/settings/", skin_settings_view, name="skin_settings"),
    ]
