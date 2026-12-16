from django.urls import path

from reports import views

urlpatterns = [
    path("reports/dashboard/", views.DashboardView.as_view(), name="reports-dashboard"),
    path("reports/issues/", views.IssueReportView.as_view(), name="reports-issues"),
    path("reports/consumption/", views.ConsumptionReportView.as_view(), name="reports-consumption"),
    path(
        "reports/issued-vs-consumed/",
        views.IssuedVsConsumedReportView.as_view(),
        name="reports-issued-vs-consumed",
    ),
    path("reports/item-ledger/", views.ItemLedgerReportView.as_view(), name="reports-item-ledger"),
    path("reports/losses/", views.LossesReportView.as_view(), name="reports-losses"),
]
