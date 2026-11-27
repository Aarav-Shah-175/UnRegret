"""Admin registration for ai models."""

from django.contrib import admin

from ai.models import AiNote, MemoryNote

admin.site.register(MemoryNote)
admin.site.register(AiNote)
