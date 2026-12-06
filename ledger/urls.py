"""URL routes for the Regret Ledger, worth ratings, buddy notes, and allocation."""

from django.urls import URLPattern, path

from ledger.views import (
    allocation_view,
    commitment_add_view,
    commitment_checkin_view,
    commitment_close_view,
    commitment_delete_usage_event_view,
    commitment_delete_view,
    commitment_detail_view,
    commitment_edit_view,
    commitment_list_view,
    commitment_note_reply_view,
    commitment_period_mode_view,
    commitment_promise_view,
    commitment_rate_view,
)

app_name = "ledger"

urlpatterns: list[URLPattern] = [
    path("", commitment_list_view, name="list"),
    path("add/", commitment_add_view, name="add"),
    path("allocation/", allocation_view, name="allocation"),
    path("period-mode/", commitment_period_mode_view, name="period_mode"),
    path("<int:pk>/", commitment_detail_view, name="detail"),
    path("<int:pk>/edit/", commitment_edit_view, name="edit"),
    path("<int:pk>/promise/", commitment_promise_view, name="promise"),
    path("<int:pk>/checkin/", commitment_checkin_view, name="checkin"),
    path(
        "<int:pk>/checkin/<int:event_id>/delete/",
        commitment_delete_usage_event_view,
        name="delete_usage_event",
    ),
    path("<int:pk>/rate/", commitment_rate_view, name="rate"),
    path("<int:pk>/note-reply/", commitment_note_reply_view, name="note_reply"),
    path("<int:pk>/close/", commitment_close_view, name="close"),
    path("<int:pk>/delete/", commitment_delete_view, name="delete"),
]
