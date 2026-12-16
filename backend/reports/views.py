"""Admin report and dashboard views."""

from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole
from reports import dashboard, exporters, filters, queries

EXPORT_HANDLERS = {
    "csv": ("text/csv; charset=utf-8", exporters.to_csv),
    "xlsx": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        exporters.to_xlsx,
    ),
    "pdf": ("application/pdf", exporters.to_pdf),
}


class DashboardView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        return Response(dashboard.get_dashboard_data())


class _BaseReportView(APIView):
    permission_classes = [IsAdminRole]
    filter_serializer_class = None
    query_fn = None

    def get(self, request):
        serializer = self.filter_serializer_class(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = dict(serializer.validated_data)
        export_kind = params.pop("export", None)
        report = self.query_fn(**params)
        if export_kind is None:
            return Response(report.to_json_dict())

        content_type, builder = EXPORT_HANDLERS[export_kind]
        content = builder(report, request.user)
        dates = f"{report.date_from.isoformat()}_{report.date_to.isoformat()}"
        filename = f"{report.slug}_{dates}.{export_kind}"
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "no-store"
        return response


class IssueReportView(_BaseReportView):
    filter_serializer_class = filters.MessItemCategoryFilterSerializer
    query_fn = staticmethod(queries.issue_report)


class ConsumptionReportView(_BaseReportView):
    filter_serializer_class = filters.MessItemCategoryFilterSerializer
    query_fn = staticmethod(queries.consumption_report)


class IssuedVsConsumedReportView(_BaseReportView):
    filter_serializer_class = filters.MessItemCategoryFilterSerializer
    query_fn = staticmethod(queries.issued_vs_consumed_report)


class ItemLedgerReportView(_BaseReportView):
    filter_serializer_class = filters.ItemLedgerFilterSerializer
    query_fn = staticmethod(queries.item_ledger_report)


class LossesReportView(_BaseReportView):
    filter_serializer_class = filters.LossesFilterSerializer
    query_fn = staticmethod(queries.losses_report)
