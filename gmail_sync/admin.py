"""Admin registration for gmail_sync models."""

from django.contrib import admin

from gmail_sync.models import GmailConnection

admin.site.register(GmailConnection)
