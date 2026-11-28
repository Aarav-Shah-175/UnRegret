"""URL routes for read-only Gmail connection, OAuth callback, sync, disconnect, and delete."""

from django.urls import URLPattern, path

from gmail_sync.views import (
    gmail_callback_view,
    gmail_connect_view,
    gmail_delete_data_view,
    gmail_disconnect_view,
    gmail_start_oauth_view,
    gmail_sync_view,
)

app_name = "gmail_sync"

urlpatterns: list[URLPattern] = [
    path("gmail/connect/", gmail_connect_view, name="connect"),
    path("gmail/start/", gmail_start_oauth_view, name="start"),
    path("gmail/callback/", gmail_callback_view, name="callback"),
    path("gmail/sync/", gmail_sync_view, name="sync"),
    path("gmail/disconnect/", gmail_disconnect_view, name="disconnect"),
    path("gmail/delete-data/", gmail_delete_data_view, name="delete_data"),
]
