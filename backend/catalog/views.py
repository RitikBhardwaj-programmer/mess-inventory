"""Catalog master data API views."""

from rest_framework import generics, status
from rest_framework.response import Response

from accounts.permissions import IsAdminRole, IsMessManager, IsStoreManager, limit_to_own_mess
from catalog import services
from catalog.models import Category, Item, Mess, Unit, Vendor
from catalog.permissions import ReadOnly
from catalog.serializers import (
    CategorySerializer,
    ItemSerializer,
    MessSerializer,
    UnitSerializer,
    VendorSerializer,
)

# --- Units ---


class UnitListCreateView(generics.ListAPIView):
    permission_classes = [IsStoreManager | ((IsAdminRole | IsMessManager) & ReadOnly)]
    queryset = Unit.objects.order_by("code", "pk")
    serializer_class = UnitSerializer
    pagination_class = None

    def post(self, request):
        serializer = UnitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        unit = services.create_unit(serializer.validated_data, actor=request.user)
        return Response(UnitSerializer(unit).data, status=status.HTTP_201_CREATED)


class UnitDetailView(generics.RetrieveAPIView):
    permission_classes = [IsStoreManager | ((IsAdminRole | IsMessManager) & ReadOnly)]
    queryset = Unit.objects.order_by("code", "pk")
    serializer_class = UnitSerializer

    def patch(self, request, pk):
        def validate(unit):
            serializer = UnitSerializer(unit, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            return serializer.validated_data

        unit = services.update_unit(pk, validate, actor=request.user)
        return Response(UnitSerializer(unit).data)

    def delete(self, request, pk):
        services.delete_unit(pk, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Categories ---


class CategoryListCreateView(generics.ListAPIView):
    permission_classes = [IsAdminRole | ((IsStoreManager | IsMessManager) & ReadOnly)]
    queryset = Category.objects.order_by("name", "pk")
    serializer_class = CategorySerializer
    pagination_class = None

    def post(self, request):
        category = services.create_object(CategorySerializer, request.data, actor=request.user)
        return Response(CategorySerializer(category).data, status=status.HTTP_201_CREATED)


class CategoryDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAdminRole | ((IsStoreManager | IsMessManager) & ReadOnly)]
    queryset = Category.objects.order_by("name", "pk")
    serializer_class = CategorySerializer

    def patch(self, request, pk):
        category = services.update_object(
            Category.objects.all(), pk, CategorySerializer, request.data, actor=request.user
        )
        return Response(CategorySerializer(category).data)


# --- Items ---


class ItemListCreateView(generics.ListAPIView):
    permission_classes = [(IsAdminRole | IsStoreManager) | (IsMessManager & ReadOnly)]
    queryset = Item.objects.select_related("category", "unit").order_by("name", "pk")
    serializer_class = ItemSerializer
    filterset_fields = ["is_active", "category", "unit"]
    pagination_class = None

    def post(self, request):
        item = services.create_object(ItemSerializer, request.data, actor=request.user)
        return Response(ItemSerializer(item).data, status=status.HTTP_201_CREATED)


class ItemDetailView(generics.RetrieveAPIView):
    permission_classes = [(IsAdminRole | IsStoreManager) | (IsMessManager & ReadOnly)]
    queryset = Item.objects.select_related("category", "unit").order_by("name", "pk")
    serializer_class = ItemSerializer

    def patch(self, request, pk):
        item = services.update_object(
            Item.objects.all(), pk, ItemSerializer, request.data, actor=request.user
        )
        item = Item.objects.select_related("category", "unit").get(pk=item.pk)
        return Response(ItemSerializer(item).data)


# --- Messes ---


class MessListCreateView(generics.ListAPIView):
    permission_classes = [IsAdminRole | ((IsStoreManager | IsMessManager) & ReadOnly)]
    serializer_class = MessSerializer
    filterset_fields = ["is_active"]
    pagination_class = None

    def get_queryset(self):
        return limit_to_own_mess(Mess.objects.order_by("name", "pk"), self.request.user, "pk")

    def post(self, request):
        mess = services.create_object(MessSerializer, request.data, actor=request.user)
        return Response(MessSerializer(mess).data, status=status.HTTP_201_CREATED)


class MessDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAdminRole | ((IsStoreManager | IsMessManager) & ReadOnly)]
    serializer_class = MessSerializer

    def get_queryset(self):
        return limit_to_own_mess(Mess.objects.order_by("name", "pk"), self.request.user, "pk")

    def patch(self, request, pk):
        mess = services.update_object(
            self.get_queryset(), pk, MessSerializer, request.data, actor=request.user
        )
        return Response(MessSerializer(mess).data)


# --- Vendors ---


class VendorListCreateView(generics.ListAPIView):
    permission_classes = [IsAdminRole | (IsStoreManager & ReadOnly)]
    queryset = Vendor.objects.order_by("name", "pk")
    serializer_class = VendorSerializer
    filterset_fields = ["is_active"]
    pagination_class = None

    def post(self, request):
        vendor = services.create_object(VendorSerializer, request.data, actor=request.user)
        return Response(VendorSerializer(vendor).data, status=status.HTTP_201_CREATED)


class VendorDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAdminRole | (IsStoreManager & ReadOnly)]
    queryset = Vendor.objects.order_by("name", "pk")
    serializer_class = VendorSerializer

    def patch(self, request, pk):
        vendor = services.update_object(
            Vendor.objects.all(), pk, VendorSerializer, request.data, actor=request.user
        )
        return Response(VendorSerializer(vendor).data)
