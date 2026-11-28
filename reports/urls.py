"""URL routes for monthly worthiness reports and CSV exports."""

from django.urls import URLPattern, path

from reports.views import monthly_report_csv_view, monthly_report_view

app_name = "reports"

urlpatterns: list[URLPattern] = [
    path("reports/", monthly_report_view, name="monthly"),
    path("reports/export.csv", monthly_report_csv_view, name="export_csv"),
]
