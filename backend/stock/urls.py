from django.urls import path

from stock import views

urlpatterns = [
    path("stock/receipts/", views.ReceiptView.as_view(), name="stock-receipt"),
    path("stock/issues/", views.IssueView.as_view(), name="stock-issue"),
    path("stock/returns/", views.ReturnView.as_view(), name="stock-return"),
    path("stock/consumption/", views.ConsumptionView.as_view(), name="stock-consumption"),
    path("stock/wastage/", views.WastageView.as_view(), name="stock-wastage"),
    path("stock/adjustments/", views.AdjustmentView.as_view(), name="stock-adjustment"),
    path(
        "stock/issues/<int:pk>/accept/", views.IssueAcceptView.as_view(), name="stock-issue-accept"
    ),
    path(
        "stock/issues/<int:pk>/dispute/",
        views.IssueDisputeView.as_view(),
        name="stock-issue-dispute",
    ),
    path(
        "stock/issues/<int:pk>/cancel/", views.IssueCancelView.as_view(), name="stock-issue-cancel"
    ),
    path(
        "stock/issues/<int:pk>/resolve-cancel/",
        views.IssueResolveCancelView.as_view(),
        name="stock-issue-resolve-cancel",
    ),
    path(
        "stock/issues/<int:pk>/resolve-confirm/",
        views.IssueResolveConfirmView.as_view(),
        name="stock-issue-resolve-confirm",
    ),
    path(
        "stock/issues/<int:pk>/resolve-loss/",
        views.IssueResolveLossView.as_view(),
        name="stock-issue-resolve-loss",
    ),
    path(
        "stock/returns/<int:pk>/accept/",
        views.ReturnAcceptView.as_view(),
        name="stock-return-accept",
    ),
    path(
        "stock/returns/<int:pk>/dispute/",
        views.ReturnDisputeView.as_view(),
        name="stock-return-dispute",
    ),
    path(
        "stock/returns/<int:pk>/cancel/",
        views.ReturnCancelView.as_view(),
        name="stock-return-cancel",
    ),
    path(
        "stock/returns/<int:pk>/resolve-cancel/",
        views.ReturnResolveCancelView.as_view(),
        name="stock-return-resolve-cancel",
    ),
    path(
        "stock/returns/<int:pk>/resolve-confirm/",
        views.ReturnResolveConfirmView.as_view(),
        name="stock-return-resolve-confirm",
    ),
    path("stock/movements/", views.MovementListView.as_view(), name="stock-movement-list"),
    path(
        "stock/movements/<int:pk>/",
        views.MovementDetailView.as_view(),
        name="stock-movement-detail",
    ),
    path(
        "stock/movements/<int:pk>/correct/",
        views.MovementCorrectView.as_view(),
        name="stock-movement-correct",
    ),
    path(
        "stock/movements/<int:pk>/bill/",
        views.ReceiptBillView.as_view(),
        name="stock-movement-bill",
    ),
    path("stock/balances/store/", views.StoreBalanceView.as_view(), name="stock-store-balance"),
    path(
        "stock/balances/messes/<int:pk>/",
        views.MessBalanceView.as_view(),
        name="stock-mess-balance",
    ),
]
