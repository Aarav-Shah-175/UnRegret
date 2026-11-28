"""URL routes for the Check-These queue, Paste-a-Receipt, and Memory controls."""

from django.urls import URLPattern, path

from ai.views import (
    memory_delete_view,
    memory_edit_view,
    memory_list_view,
    memory_summarize_view,
    queue_confirm_view,
    queue_dismiss_view,
    queue_edit_view,
    queue_list_view,
    queue_paste_view,
)

app_name = "ai"

urlpatterns: list[URLPattern] = [
    path("check/", queue_list_view, name="queue"),
    path("check/paste/", queue_paste_view, name="paste"),
    path("check/<int:pk>/confirm/", queue_confirm_view, name="queue_confirm"),
    path("check/<int:pk>/edit/", queue_edit_view, name="queue_edit"),
    path("check/<int:pk>/dismiss/", queue_dismiss_view, name="queue_dismiss"),
    path("memory/", memory_list_view, name="memory"),
    path("memory/summarize/", memory_summarize_view, name="memory_summarize"),
    path("memory/<int:pk>/edit/", memory_edit_view, name="memory_edit"),
    path("memory/<int:pk>/delete/", memory_delete_view, name="memory_delete"),
]
