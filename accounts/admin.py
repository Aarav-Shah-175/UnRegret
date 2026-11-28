"""Admin registration for accounts models."""

from django.contrib import admin

from accounts.models import PreferenceWeight, UserProfile

admin.site.register(UserProfile)
admin.site.register(PreferenceWeight)
