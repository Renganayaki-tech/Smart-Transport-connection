from django.urls import path

from .views import (
    OwnerExpenseCreateView,
    DriverExpenseSubmitView,
    OwnerExpenseRejectView,
    OwnerExpenseApproveView,
    ExpenseReceiptDownloadView,
    OwnerExpenseCancelView,
    OwnerExpenseReimbursementView,
    DriverExpenseListView,
    DriverExpenseClaimSubmitView,
    DriverExpenseClaimListView,
    OwnerExpenseClaimListView,
    OwnerExpenseClaimReviewView,
)

urlpatterns = [
    path("driver-my-claims/", DriverExpenseClaimListView.as_view(), name="driver-expense-claims"),
    path("driver-submit-claim/", DriverExpenseClaimSubmitView.as_view(), name="driver-expense-claim-submit"),
    path("claims/", OwnerExpenseClaimListView.as_view(), name="owner-expense-claims"),
    path("claims/<uuid:claim_id>/<str:decision>/", OwnerExpenseClaimReviewView.as_view(), name="owner-expense-claim-review"),
    path("driver-my-expenses/", DriverExpenseListView.as_view(), name="driver-expense-list"),
    path(
        "",
        OwnerExpenseCreateView.as_view(),
        name="expense-list",
    ),

    path(
        "create/",
        OwnerExpenseCreateView.as_view(),
        name="expense-create",
    ),

    path(
        "driver-submit/",
        DriverExpenseSubmitView.as_view(),
        name="driver-expense-submit",
    ),

    path(
        "<uuid:expense_id>/reject/",
        OwnerExpenseRejectView.as_view(),
        name="expense-reject",
    ),

    path(
        "<uuid:expense_id>/approve/",
        OwnerExpenseApproveView.as_view(),
        name="expense-approve",
    ),

    path(
        "<uuid:expense_id>/receipt/",
        ExpenseReceiptDownloadView.as_view(),
        name="expense-receipt-download",
    ),
    
    path(
    "<uuid:expense_id>/cancel/",
    OwnerExpenseCancelView.as_view(),
    name="owner-expense-cancel",
    ),
    
    path(
    "<uuid:expense_id>/reimbursements/",
    OwnerExpenseReimbursementView.as_view(),
    name="owner-expense-reimbursement",
    ),
]