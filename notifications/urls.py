"""URL routes for the in-app notifications inbox."""

from django.urls import URLPattern, path

from notifications.views import (
    notification_cron_view,
    notification_mark_all_read_view,
    notification_mark_read_view,
    notifications_inbox_view,
)

app_name = "notifications"

urlpatterns: list[URLPattern] = [
    path("notifications/", notifications_inbox_view, name="inbox"),
    path("notifications/cron/", notification_cron_view, name="cron"),
    path("notifications/<int:pk>/read/", notification_mark_read_view, name="mark_read"),
    path("notifications/mark-all-read/", notification_mark_all_read_view, name="mark_all_read"),
]
