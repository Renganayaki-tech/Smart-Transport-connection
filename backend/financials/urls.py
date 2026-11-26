from django.urls import path

from .views import (
    CustomerPaymentCreateView,
    CustomerRefundCreateView,
    DriverPaymentTransactionCreateView,
    DriverPaymentSummaryView,
    SettlementCreateView,
    RentAdjustmentCreateView,
    CommissionAdjustmentCreateView,
    TripFinancialSummaryView,
)


urlpatterns = [
    # Customer payments and refunds
    path(
        "trips/<uuid:trip_id>/payments/",
        CustomerPaymentCreateView.as_view(),
        name="customer-payment-create",
    ),
    path(
        "payments/<uuid:payment_id>/refunds/",
        CustomerRefundCreateView.as_view(),
        name="customer-refund-create",
    ),

    # Driver payments
    path(
        "driver-payments/<uuid:driver_payment_id>/transactions/",
        DriverPaymentTransactionCreateView.as_view(),
        name="driver-payment-transaction-create",
    ),
    path(
        "driver-payments/<uuid:driver_payment_id>/summary/",
        DriverPaymentSummaryView.as_view(),
        name="driver-payment-summary",
    ),

    # Settlements
    path(
        "settlements/",
        SettlementCreateView.as_view(),
        name="settlement-create",
    ),

    # Financial adjustments
    path(
        "trips/<uuid:trip_id>/rent-adjustments/",
        RentAdjustmentCreateView.as_view(),
        name="rent-adjustment-create",
    ),
    path(
        "commissions/<uuid:commission_id>/adjustments/",
        CommissionAdjustmentCreateView.as_view(),
        name="commission-adjustment-create",
    ),

    # Trip financial summary
    path(
        "trips/<uuid:trip_id>/summary/",
        TripFinancialSummaryView.as_view(),
        name="trip-financial-summary",
    ),
]