"""Admin registration for notifications models."""

from django.contrib import admin

from notifications.models import Notification, PromptLog

admin.site.register(PromptLog)
admin.site.register(Notification)
