from django.contrib import admin

from .models import (
    Commission,
    Payment,
    Refund,
    DriverPayment,
    DriverPaymentTransaction,
    Settlement,
    FinancialAdjustment,
    FinancialAuditLog,
)


class FinancialReadOnlyAdmin(admin.ModelAdmin):
    """
    Read-only admin access for financial records.

    Only superusers can view these records.
    No one can add, edit or delete records through Django Admin.
    """

    def get_readonly_fields(self, request, obj=None):
        # Display every model field as read-only.
        return tuple(
            field.name
            for field in self.model._meta.concrete_fields
        )

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Commission)
class CommissionAdmin(FinancialReadOnlyAdmin):
    list_display = (
        "id",
        "trip",
        "commission_type",
        "calculation_method",
        "calculated_amount",
        "payer_type",
        "recipient_type",
        "status",
        "created_at",
    )

    list_filter = (
        "commission_type",
        "calculation_method",
        "payer_type",
        "recipient_type",
        "status",
    )


@admin.register(Payment)
class PaymentAdmin(FinancialReadOnlyAdmin):
    list_display = (
        "id",
        "trip",
        "amount",
        "payment_method",
        "recipient_type",
        "received_on_behalf_of_business",
        "payment_date",
        "recorded_by",
    )

    list_filter = (
        "payment_method",
        "recipient_type",
        "payment_date",
    )


@admin.register(Refund)
class RefundAdmin(FinancialReadOnlyAdmin):
    list_display = (
        "id",
        "payment",
        "amount",
        "refund_method",
        "refund_date",
        "recorded_by",
    )

    list_filter = (
        "refund_method",
        "refund_date",
    )


@admin.register(DriverPayment)
class DriverPaymentAdmin(FinancialReadOnlyAdmin):
    list_display = (
        "id",
        "trip",
        "driver",
        "version",
        "agreed_amount",
        "status",
        "created_at",
    )

    list_filter = (
        "status",
        "created_at",
    )


@admin.register(DriverPaymentTransaction)
class DriverPaymentTransactionAdmin(FinancialReadOnlyAdmin):
    list_display = (
        "id",
        "driver_payment",
        "amount",
        "payment_method",
        "payment_date",
        "recorded_by",
    )

    list_filter = (
        "payment_method",
        "payment_date",
    )


@admin.register(Settlement)
class SettlementAdmin(FinancialReadOnlyAdmin):
    list_display = (
        "id",
        "business",
        "trip",
        "payment",
        "driver_payment_transaction",
        "settled_on",
        "recorded_by",
    )

    list_filter = (
        "settled_on",
    )


@admin.register(FinancialAdjustment)
class FinancialAdjustmentAdmin(FinancialReadOnlyAdmin):
    list_display = (
        "id",
        "trip",
        "adjustment_type",
        "amount_delta",
        "commission",
        "recorded_by",
        "created_at",
    )

    list_filter = (
        "adjustment_type",
        "created_at",
    )


@admin.register(FinancialAuditLog)
class FinancialAuditLogAdmin(FinancialReadOnlyAdmin):
    list_display = (
        "id",
        "business",
        "trip",
        "action",
        "target_type",
        "target_id",
        "actor",
        "created_at",
    )

    list_filter = (
        "action",
        "target_type",
        "created_at",
    )

    search_fields = (
        "id",
        "target_id",
    )
