"""Admin registration for reports models."""

from django.contrib import admin

from reports.models import MonthlyReview

admin.site.register(MonthlyReview)
