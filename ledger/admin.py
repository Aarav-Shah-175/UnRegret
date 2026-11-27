"""Admin registration for ledger models."""

from django.contrib import admin

from ledger.models import Commitment, PromisePlan, UsageEvent

admin.site.register(Commitment)
admin.site.register(PromisePlan)
admin.site.register(UsageEvent)
