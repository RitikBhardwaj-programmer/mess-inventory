from django.urls import path

from catalog import views

urlpatterns = [
    path("units/", views.UnitListCreateView.as_view(), name="unit-list"),
    path("units/<int:pk>/", views.UnitDetailView.as_view(), name="unit-detail"),
    path("categories/", views.CategoryListCreateView.as_view(), name="category-list"),
    path("categories/<int:pk>/", views.CategoryDetailView.as_view(), name="category-detail"),
    path("items/", views.ItemListCreateView.as_view(), name="item-list"),
    path("items/<int:pk>/", views.ItemDetailView.as_view(), name="item-detail"),
    path("messes/", views.MessListCreateView.as_view(), name="mess-list"),
    path("messes/<int:pk>/", views.MessDetailView.as_view(), name="mess-detail"),
    path("vendors/", views.VendorListCreateView.as_view(), name="vendor-list"),
    path("vendors/<int:pk>/", views.VendorDetailView.as_view(), name="vendor-detail"),
]
