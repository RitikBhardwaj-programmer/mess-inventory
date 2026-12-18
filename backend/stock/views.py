"""Stock API views. Each view names its roles; `stock/services.py` does the work."""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.http import content_disposition_header
from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole, IsMessManager, IsStoreManager, limit_to_own_mess
from catalog.models import Item, Mess
from stock import bills, serializers, services
from stock.filters import BalanceFilter, MovementFilter
from stock.models import ReceiptBill, StockMovement
from stock.permissions import entry_mess, visible_movements


def _with_details(movements):
    return bills.with_has_bill(
        movements.select_related(
            "item__unit", "mess", "vendor", "created_by", "reversal"
        ).prefetch_related("events__actor")
    )


def _validated(serializer_class, request):
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _entry_response(result):
    """201 with the new rows, or 200 with the rows of the first save for a repeated UUID."""
    movements, created = result
    data = serializers.MovementSerializer(_with_details(movements), many=True).data
    return Response(
        {"movements": data}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
    )


def _movement_response(movement):
    movement = _with_details(StockMovement.objects.all()).get(pk=movement.pk)
    return Response(serializers.MovementSerializer(movement).data)


# --- New entries ---
# The Admin makes no entries: the managers record stock, the Admin corrects and resolves.


class ReceiptView(APIView):
    permission_classes = [IsStoreManager]

    def post(self, request):
        data = _validated(serializers.ReceiptSerializer, request)
        return _entry_response(services.receipt(request.user, data))


class IssueView(APIView):
    permission_classes = [IsStoreManager]

    def post(self, request):
        data = _validated(serializers.IssueSerializer, request)
        return _entry_response(services.issue(request.user, data))


class _LocationEntryView(APIView):
    """An entry at the location that `entry_mess()` finds for the user."""

    serializer_class = None
    service = None

    def post(self, request):
        data = _validated(self.serializer_class, request)
        mess = entry_mess(request.user, data)
        return _entry_response(self.service(request.user, mess, data))


class ReturnView(_LocationEntryView):
    permission_classes = [IsMessManager]
    serializer_class = serializers.MessEntrySerializer
    service = staticmethod(services.return_stock)


class ConsumptionView(_LocationEntryView):
    permission_classes = [IsMessManager]
    serializer_class = serializers.MessEntrySerializer
    service = staticmethod(services.consume)


class WastageView(_LocationEntryView):
    permission_classes = [IsStoreManager | IsMessManager]
    serializer_class = serializers.WastageSerializer
    service = staticmethod(services.waste)


class AdjustmentView(_LocationEntryView):
    permission_classes = [IsStoreManager]
    serializer_class = serializers.AdjustmentSerializer
    service = staticmethod(services.adjust)


# --- Status of an issue or a return ---


class _StatusView(APIView):
    """POST a note; `service` changes the status of one visible movement of `type`."""

    type = None
    service = None
    serializer_class = serializers.OptionalNoteSerializer

    def post(self, request, pk):
        # First, so that an invisible movement gives 404 for every body.
        movements = visible_movements(request.user).filter(type=self.type)
        get_object_or_404(movements, pk=pk)
        note = _validated(self.serializer_class, request)["note"]
        return _movement_response(self.service(request.user, movements, pk, note))


class IssueAcceptView(_StatusView):
    permission_classes = [IsMessManager]
    type = StockMovement.Type.ISSUE
    service = staticmethod(services.accept)


class IssueDisputeView(_StatusView):
    permission_classes = [IsMessManager]
    type = StockMovement.Type.ISSUE
    service = staticmethod(services.dispute)
    serializer_class = serializers.RequiredNoteSerializer


class IssueCancelView(_StatusView):
    permission_classes = [IsStoreManager | IsAdminRole]
    type = StockMovement.Type.ISSUE
    service = staticmethod(services.cancel)


class IssueResolveCancelView(_StatusView):
    permission_classes = [IsAdminRole]
    type = StockMovement.Type.ISSUE
    service = staticmethod(services.resolve_cancel)
    serializer_class = serializers.RequiredNoteSerializer


class IssueResolveConfirmView(_StatusView):
    permission_classes = [IsAdminRole]
    type = StockMovement.Type.ISSUE
    service = staticmethod(services.resolve_confirm)
    serializer_class = serializers.RequiredNoteSerializer


class IssueResolveLossView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, pk):
        issues = visible_movements(request.user).filter(type=StockMovement.Type.ISSUE)
        get_object_or_404(issues, pk=pk)
        data = _validated(serializers.ResolveLossSerializer, request)
        return _entry_response(services.resolve_loss(request.user, issues, pk, data))


class ReturnAcceptView(_StatusView):
    permission_classes = [IsStoreManager]
    type = StockMovement.Type.RETURN
    service = staticmethod(services.accept)


class ReturnDisputeView(_StatusView):
    permission_classes = [IsStoreManager]
    type = StockMovement.Type.RETURN
    service = staticmethod(services.dispute)
    serializer_class = serializers.RequiredNoteSerializer


class ReturnCancelView(_StatusView):
    permission_classes = [IsMessManager | IsAdminRole]
    type = StockMovement.Type.RETURN
    service = staticmethod(services.cancel)


class ReturnResolveCancelView(_StatusView):
    permission_classes = [IsAdminRole]
    type = StockMovement.Type.RETURN
    service = staticmethod(services.resolve_cancel)
    serializer_class = serializers.RequiredNoteSerializer


class ReturnResolveConfirmView(_StatusView):
    permission_classes = [IsAdminRole]
    type = StockMovement.Type.RETURN
    service = staticmethod(services.resolve_confirm)
    serializer_class = serializers.RequiredNoteSerializer


# --- Movements ---


class MovementPagination(PageNumberPagination):
    page_size = 50


class MovementListView(generics.ListAPIView):
    """Newest business date first. Who sees which rows: `visible_movements()`."""

    permission_classes = [IsStoreManager | IsMessManager | IsAdminRole]
    serializer_class = serializers.MovementSerializer
    filterset_class = MovementFilter
    pagination_class = MovementPagination

    def get_queryset(self):
        return _with_details(visible_movements(self.request.user)).order_by("-date", "-pk")


class MovementDetailView(generics.RetrieveAPIView):
    permission_classes = [IsStoreManager | IsMessManager | IsAdminRole]
    serializer_class = serializers.MovementSerializer
    filter_backends = []

    def get_queryset(self):
        return _with_details(visible_movements(self.request.user))


class MovementCorrectView(APIView):
    """Which rows a role can correct: `may_correct()`."""

    permission_classes = [IsStoreManager | IsMessManager | IsAdminRole]

    def post(self, request, pk):
        movements = visible_movements(request.user)
        movement = get_object_or_404(movements, pk=pk)
        fields = serializers.sent_replacement_fields(request.data)
        services.check_correctable(request.user, movement, fields)
        data = _validated(serializers.CorrectSerializer, request)
        return _entry_response(services.correct(request.user, movements, pk, data))


class ReceiptBillView(APIView):
    """The vendor's bill or challan of the save a receipt row belongs to.

    GET downloads it (Admin and Store Manager). POST attaches it once (Store Manager only):
    a bill is evidence, so a second one is refused with 409 instead of replacing the first.
    """

    parser_classes = [MultiPartParser]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsStoreManager()]
        return [(IsStoreManager | IsAdminRole)()]

    def _receipt(self, request, pk):
        # Rows of a vendor delivery only: a correction's new receipt row is not a second
        # delivery, so it gets no bill of its own (the original row keeps the bill).
        receipts = bills.takes_bill(visible_movements(request.user))
        return get_object_or_404(receipts, pk=pk)

    def get(self, request, pk):
        receipt = self._receipt(request, pk)
        bill = ReceiptBill.objects.filter(request_id=receipt.request_id).first()
        if bill is None:
            raise NotFound("This receipt has no bill.")
        response = HttpResponse(bytes(bill.data), content_type=bill.content_type)
        response["Content-Disposition"] = content_disposition_header(True, bill.filename)
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request, pk):
        receipt = self._receipt(request, pk)
        if ReceiptBill.objects.filter(request_id=receipt.request_id).exists():
            return _bill_exists()
        # Before `request.FILES`, which reads the whole body to disk.
        bills.check_body_size(request)
        data, content_type, filename = bills.read_upload(request.FILES.get("file"))
        try:
            with transaction.atomic():
                ReceiptBill.objects.create(
                    request_id=receipt.request_id,
                    filename=filename,
                    content_type=content_type,
                    size=len(data),
                    data=data,
                    uploaded_by=request.user,
                )
        except IntegrityError:
            # Another upload for the same save won the race.
            return _bill_exists()
        return Response(
            {"filename": filename, "content_type": content_type, "size": len(data)},
            status=status.HTTP_201_CREATED,
        )


def _bill_exists():
    return Response(
        {"detail": "This receipt already has a bill. A bill cannot be replaced."},
        status=status.HTTP_409_CONFLICT,
    )


# --- Balances ---


class _BalanceView(generics.ListAPIView):
    """The current stock at one location, one row per item.

    Shows every active item, and an inactive one while it still has stock.
    `?in_stock=true` leaves out the items without stock.
    """

    queryset = Item.objects.select_related("category", "unit").order_by("name", "pk")
    serializer_class = serializers.BalanceSerializer
    filterset_class = BalanceFilter
    pagination_class = None

    def get_location(self):
        raise NotImplementedError

    def list(self, request, *args, **kwargs):
        stock = services.balances(self.get_location())
        in_stock_only = request.query_params.get("in_stock") == "true"
        items = []
        for item in self.filter_queryset(self.get_queryset()):
            item.balance = stock.get(item.pk, Decimal("0"))
            if item.balance or (item.is_active and not in_stock_only):
                items.append(item)
        return Response(self.get_serializer(items, many=True).data)


class StoreBalanceView(_BalanceView):
    permission_classes = [IsStoreManager | IsAdminRole]

    def get_location(self):
        return services.STORE


class MessBalanceView(_BalanceView):
    permission_classes = [IsMessManager | IsAdminRole]

    def get_location(self):
        messes = limit_to_own_mess(Mess.objects.all(), self.request.user, "pk")
        return get_object_or_404(messes, pk=self.kwargs["pk"])
