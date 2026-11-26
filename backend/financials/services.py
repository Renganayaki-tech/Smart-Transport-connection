from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum

from drivers.models import DriverProfile, DriverBusiness
from trips.models import Trip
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

from expenses.services import get_total_approved_trip_expenses

def write_financial_audit(
    *,
    owner,
    trip,
    action,
    target_type,
    target_id,
    after_data,
    before_data=None,
    reason="",
):
    """
    Create an immutable audit record for a financial operation.
    Call this inside the operation's atomic transaction.
    """
    audit = FinancialAuditLog(
        business=trip.business,
        trip=trip,
        actor=owner,
        action=action,
        target_type=target_type,
        target_id=target_id,
        after_data=after_data,
        reason=reason,
        before_data=before_data,
    )
    audit.full_clean()
    audit.save()
    return audit

def get_adjusted_trip_rent(*, trip):
    rent_adjustments = FinancialAdjustment.objects.filter(
        trip=trip,
        adjustment_type=(
            FinancialAdjustment.AdjustmentType.RENT_CORRECTION
        ),
    ).aggregate(total=Sum("amount_delta"))["total"] or Decimal("0.00")

    return trip.agreed_rent + rent_adjustments


def get_adjusted_commission_amount(*, commission):
    adjustments = FinancialAdjustment.objects.filter(
        commission=commission,
        adjustment_type=(
            FinancialAdjustment.AdjustmentType.COMMISSION_CORRECTION
        ),
    ).aggregate(total=Sum("amount_delta"))["total"] or Decimal("0.00")

    return commission.calculated_amount + adjustments

def get_eligible_business_collections(*, trip):
    """
    Return net customer payments belonging to the business.

    Eligible payments:
    1. Received directly by the business.
    2. Received by a driver on behalf of the business.

    Refunds linked to these payments are deducted.
    """

    eligible_payments = Payment.objects.filter(
        trip=trip,
        payment_purpose=Payment.PaymentPurpose.CUSTOMER_RENT,
    ).filter(
        Q(recipient_type=Payment.RecipientType.BUSINESS)
        |
        Q(
            recipient_type=Payment.RecipientType.DRIVER,
            received_on_behalf_of_business=True,
        )
    )

    payment_total = eligible_payments.aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")

    refund_total = Refund.objects.filter(
        payment__in=eligible_payments
    ).aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")

    return payment_total - refund_total

def get_customer_outstanding(*, trip):
    """
    Calculate outstanding customer rent after eligible payments
    and refunds.
    """

    total_collections = get_eligible_business_collections(
        trip=trip
    )

    adjusted_rent = get_adjusted_trip_rent(trip=trip)
    outstanding = adjusted_rent - total_collections

    return max(outstanding, Decimal("0.00"))

@transaction.atomic
def create_customer_payment(*, owner, trip_id, payment_data):
    """
    Record a customer rent payment safely.

    The Trip row is locked before checking existing payments.
    This prevents concurrent requests from over-collecting.
    """

    # 1. Lock the Trip first.
    try:
        trip = (
            Trip.objects.select_for_update()
            .select_related("business")
            .get(
                id=trip_id,
                business__owner=owner,
            )
        )
    except Trip.DoesNotExist:
        raise ValidationError(
            "Trip not found or you do not have permission to access it."
        )

    # 2. Reject new customer rent payments for cancelled trips.
    if trip.status == Trip.Status.CANCELLED:
        raise ValidationError(
            "Customer rent payments cannot be recorded "
            "for a cancelled trip."
        )

    if not trip.business.is_active:
        raise ValidationError(
            "Payments cannot be recorded for an inactive business."
        )

    # 3. Validate the payment recipient driver, if applicable.
    recipient_type = payment_data.get("recipient_type")
    recipient_driver = payment_data.get("recipient_driver")

    if recipient_type == Payment.RecipientType.DRIVER:

        if recipient_driver is None:
            raise ValidationError(
                "Select a driver who received the payment."
            )

        try:
            driver = (
                DriverProfile.objects.select_for_update()
                .get(id=recipient_driver.id)
            )
        except DriverProfile.DoesNotExist:
            raise ValidationError(
                "The selected recipient driver was not found."
            )

        if not driver.is_active:
            raise ValidationError(
                "The recipient driver is inactive."
            )

        try:
            association = (
                DriverBusiness.objects.select_for_update()
                .get(
                    business_id=trip.business_id,
                    driver_id=driver.id,
                )
            )
        except DriverBusiness.DoesNotExist:
            raise ValidationError(
                "The recipient driver is not associated "
                "with this business."
            )

        if association.status != DriverBusiness.AssociationStatus.ACTIVE:
            raise ValidationError(
                "The recipient driver does not have an active "
                "business association."
            )

    # 4. Validate payment amount.
    amount = payment_data.get("amount")

    if amount is None or amount <= Decimal("0.00"):
        raise ValidationError(
            "Payment amount must be greater than zero."
        )

    # 5. Calculate current outstanding while Trip is locked.
    outstanding = get_customer_outstanding(trip=trip)

    if amount > outstanding:
        raise ValidationError(
            f"Payment exceeds the outstanding amount of ₹{outstanding}."
        )

    # 6. Construct the payment using trusted Trip and owner data.
    allowed_fields = {
        "payment_purpose",
        "amount",
        "payment_date",
        "payment_method",
        "payer_name",
        "payer_contact",
        "recipient_type",
        "recipient_driver",
        "recipient_name",
        "received_on_behalf_of_business",
        "reference",
        "notes",
    }

    clean_data = {
        key: value
        for key, value in payment_data.items()
        if key in allowed_fields
    }

    payment = Payment(
        trip=trip,
        business=trip.business,
        recorded_by=owner,
        **clean_data,
    )

    # Model.save() does not automatically call full_clean().
    payment.full_clean()
    payment.save()
    write_financial_audit(
    owner=owner,
    trip=trip,
    action=FinancialAuditLog.Action.CUSTOMER_PAYMENT_CREATED,
    target_type=FinancialAuditLog.TargetType.PAYMENT,
    target_id=payment.id,
    after_data={
        "amount": str(payment.amount),
        "payment_method": payment.payment_method,
        "recipient_type": payment.recipient_type,
        "received_on_behalf_of_business": (
            payment.received_on_behalf_of_business
        ),
    },
)
    return payment


@transaction.atomic
def create_customer_refund(*, owner, payment_id, refund_data):
    """
    Record a customer refund safely.

    Lock order:
    1. Trip
    2. Payment

    The Trip lock serializes payment and refund operations
    for the same trip.
    """

    # 1. Find the Trip associated with this payment.
    trip_id = (
        Payment.objects.filter(
            id=payment_id,
            business__owner=owner,
        )
        .values_list("trip_id", flat=True)
        .first()
    )

    if trip_id is None:
        raise ValidationError(
            "Payment not found or you do not have permission to access it."
        )

    # 2. Lock the Trip first.
    try:
        trip = (
            Trip.objects.select_for_update()
            .select_related("business")
            .get(
                id=trip_id,
                business__owner=owner,
            )
        )
    except Trip.DoesNotExist:
        raise ValidationError(
            "Trip not found or you do not have permission to access it."
        )

    # 3. Lock the Payment after locking the Trip.
    try:
        payment = (
            Payment.objects.select_for_update()
            .get(
                id=payment_id,
                trip=trip,
                business=trip.business,
            )
        )
    except Payment.DoesNotExist:
        raise ValidationError("Payment not found.")

    # 4. Only eligible customer rent payments can be refunded
    # through this business refund workflow.
    is_business_collection = (
        payment.recipient_type == Payment.RecipientType.BUSINESS
        or (
            payment.recipient_type == Payment.RecipientType.DRIVER
            and payment.received_on_behalf_of_business
        )
    )

    if (
        payment.payment_purpose != Payment.PaymentPurpose.CUSTOMER_RENT
        or not is_business_collection
    ):
        raise ValidationError(
            "This payment is not an eligible business collection."
        )

    # 5. Validate the refund amount.
    amount = refund_data.get("amount")

    if amount is None or amount <= Decimal("0.00"):
        raise ValidationError(
            "Refund amount must be greater than zero."
        )

    # 6. Calculate how much has already been refunded.
    already_refunded = Refund.objects.filter(
        payment=payment
    ).aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")

    remaining_refundable = payment.amount - already_refunded

    if amount > remaining_refundable:
        raise ValidationError(
            f"Refund exceeds the remaining refundable amount "
            f"of ₹{remaining_refundable}."
        )

    # 7. Accept only permitted refund fields.
    allowed_fields = {
        "amount",
        "refund_date",
        "refund_method",
        "reason",
        "reference",
    }

    clean_data = {
        key: value
        for key, value in refund_data.items()
        if key in allowed_fields
    }

    refund = Refund(
        payment=payment,
        recorded_by=owner,
        **clean_data,
    )

    refund.full_clean()
    refund.save()
    write_financial_audit(
    owner=owner,
    trip=trip,
    action=FinancialAuditLog.Action.CUSTOMER_REFUND_CREATED,
    target_type=FinancialAuditLog.TargetType.REFUND,
    target_id=refund.id,
    after_data={
        "amount": str(refund.amount),
        "refund_method": refund.refund_method,
    },
    reason=refund.reason,
)
    return refund


def get_driver_payment_summary(*, driver_payment):
    """
    Calculate the agreed driver compensation, amount paid,
    and remaining payable amount.
    """

    total_paid = (
        DriverPaymentTransaction.objects.filter(
            driver_payment=driver_payment
        ).aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0.00")
    )

    remaining_payable = (
        driver_payment.agreed_amount - total_paid
    )

    return {
        "agreed_amount": driver_payment.agreed_amount,
        "total_paid": total_paid,
        "remaining_payable": remaining_payable,
    }


@transaction.atomic
def create_driver_payment_transaction(
    *,
    owner,
    driver_payment_id,
    payment_data,
):
    """
    Record an actual payment made to a hired driver.

    Lock order:
    1. Trip
    2. DriverPayment arrangement

    Locking the arrangement serializes payments against the
    same agreed compensation and prevents overpayment.
    """

    # 1. Find the Trip belonging to this owner's business.
    trip_id = (
        DriverPayment.objects.filter(
            id=driver_payment_id,
            business__owner=owner,
        )
        .values_list("trip_id", flat=True)
        .first()
    )

    if trip_id is None:
        raise ValidationError(
            "Driver payment arrangement not found or you do not "
            "have permission to access it."
        )

    # 2. Lock the Trip first.
    try:
        trip = (
            Trip.objects.select_for_update()
            .get(
                id=trip_id,
                business__owner=owner,
            )
        )
    except Trip.DoesNotExist:
        raise ValidationError(
            "Trip not found or you do not have permission to access it."
        )

    # 3. Lock the driver payment arrangement.
    try:
        driver_payment = (
            DriverPayment.objects.select_for_update()
            .select_related("business", "driver")
            .get(
                id=driver_payment_id,
                trip=trip,
                business=trip.business,
            )
        )
    except DriverPayment.DoesNotExist:
        raise ValidationError(
            "Driver payment arrangement not found."
        )

    # 4. Only the current active arrangement can receive payments.
    if driver_payment.status != DriverPayment.Status.ACTIVE:
        raise ValidationError(
            "Payments cannot be recorded against a superseded "
            "driver payment arrangement."
        )

    # 5. Validate the payment amount.
    amount = payment_data.get("amount")

    if amount is None or amount <= Decimal("0.00"):
        raise ValidationError(
            "Driver payment amount must be greater than zero."
        )

    # 6. Calculate the remaining payable amount.
    summary = get_driver_payment_summary(
        driver_payment=driver_payment
    )

    remaining_payable = summary["remaining_payable"]

    if amount > remaining_payable:
        raise ValidationError(
            f"Payment exceeds the remaining driver payable "
            f"amount of ₹{remaining_payable}."
        )

    # 7. Accept only permitted transaction fields.
    allowed_fields = {
        "amount",
        "payment_date",
        "payment_method",
        "reference",
        "notes",
    }

    clean_data = {
        key: value
        for key, value in payment_data.items()
        if key in allowed_fields
    }

    # 8. Record the payment using the authenticated owner.
    payment_transaction = DriverPaymentTransaction(
        driver_payment=driver_payment,
        recorded_by=owner,
        **clean_data,
    )

    payment_transaction.full_clean()
    payment_transaction.save()
    write_financial_audit(
    owner=owner,
    trip=trip,
    action=FinancialAuditLog.Action.DRIVER_PAYMENT_CREATED,
    target_type=(
        FinancialAuditLog.TargetType.DRIVER_PAYMENT_TRANSACTION
    ),
    target_id=payment_transaction.id,
    after_data={
        "amount": str(payment_transaction.amount),
        "payment_method": payment_transaction.payment_method,
        "driver_payment_id": str(driver_payment.id),
    },
)
    return payment_transaction



@transaction.atomic
def create_settlement(
    *,
    owner,
    transaction_type,
    transaction_id,
    settled_on=None,
    reference="",
    notes="",
):
    """
    Record reconciliation of an existing customer or driver payment.

    This does not create a new financial transaction.

    Lock order:
    1. Trip
    2. Original financial transaction
    """

    # 1. Identify the Trip and verify business ownership.
    if transaction_type == "CUSTOMER_PAYMENT":
        trip_id = (
            Payment.objects.filter(
                id=transaction_id,
                business__owner=owner,
            )
            .values_list("trip_id", flat=True)
            .first()
        )

    elif transaction_type == "DRIVER_PAYMENT":
        trip_id = (
            DriverPaymentTransaction.objects.filter(
                id=transaction_id,
                driver_payment__business__owner=owner,
            )
            .values_list(
                "driver_payment__trip_id",
                flat=True,
            )
            .first()
        )

    else:
        raise ValidationError(
            "Invalid settlement transaction type."
        )

    if trip_id is None:
        raise ValidationError(
            "Transaction not found or you do not have "
            "permission to access it."
        )

    # 2. Lock the Trip first.
    try:
        trip = (
            Trip.objects.select_for_update()
            .select_related("business")
            .get(
                id=trip_id,
                business__owner=owner,
            )
        )
    except Trip.DoesNotExist:
        raise ValidationError(
            "Trip not found or you do not have permission."
        )

    # 3. Lock and retrieve the original transaction.
    if transaction_type == "CUSTOMER_PAYMENT":
        try:
            original_transaction = (
                Payment.objects.select_for_update()
                .get(
                    id=transaction_id,
                    trip=trip,
                    business=trip.business,
                )
            )
        except Payment.DoesNotExist:
            raise ValidationError(
                "Customer payment not found."
            )

        settlement_filter = {
            "payment": original_transaction,
        }

        settlement_data = {
            "payment": original_transaction,
            "driver_payment_transaction": None,
        }

    else:
        try:
            original_transaction = (
                DriverPaymentTransaction.objects.select_for_update()
                .select_related("driver_payment")
                .get(
                    id=transaction_id,
                    driver_payment__trip=trip,
                    driver_payment__business=trip.business,
                )
            )
        except DriverPaymentTransaction.DoesNotExist:
            raise ValidationError(
                "Driver payment transaction not found."
            )

        settlement_filter = {
            "driver_payment_transaction": original_transaction,
        }

        settlement_data = {
            "payment": None,
            "driver_payment_transaction": original_transaction,
        }

    # 4. Reject an already settled transaction.
    if Settlement.objects.filter(
        **settlement_filter
    ).exists():
        raise ValidationError(
            "This transaction has already been settled."
        )
    # 5. Prepare trusted Settlement data.
    settlement_data = {
        "business": trip.business,
        "trip": trip,
        "recorded_by": owner,
        "reference": reference,
        "notes": notes,
        **settlement_data,
    }

    # Only pass settled_on when the caller provides a date.
    # Otherwise, the model's timezone.localdate default applies.
    if settled_on is not None:
        settlement_data["settled_on"] = settled_on

    settlement = Settlement(**settlement_data)

    # 6. Create inside a savepoint so a database uniqueness
    # error can be converted into a useful validation error.
    try:
        with transaction.atomic():
            settlement.full_clean()
            settlement.save()
            write_financial_audit(
    owner=owner,
    trip=trip,
    action=FinancialAuditLog.Action.SETTLEMENT_CREATED,
    target_type=FinancialAuditLog.TargetType.SETTLEMENT,
    target_id=settlement.id,
    after_data={
        "payment_id": (
            str(settlement.payment_id)
            if settlement.payment_id else None
        ),
        "driver_payment_transaction_id": (
            str(settlement.driver_payment_transaction_id)
            if settlement.driver_payment_transaction_id else None
        ),
    },
)
    except IntegrityError:
        raise ValidationError(
            "This transaction has already been settled."
        )

    return settlement



def get_trip_financial_summary(*, trip):
    """
    Return a read-only financial summary for a trip.

    Completed trips:
        Calculate recognized revenue, recognized costs and net profit.

    Other trips:
        Show collections, commitments, expenses and cash payments
        without presenting unfinished trips as profitable.
    """

    zero = Decimal("0.00")

    # 1. Customer financials
    original_rent = trip.agreed_rent or zero
    adjusted_rent = get_adjusted_trip_rent(trip=trip)

    customer_collected = get_eligible_business_collections(
        trip=trip
    )

    # Only refunds against eligible business collections reduce
    # business revenue. Independent driver receipts are excluded.
    eligible_payments = Payment.objects.filter(
        trip=trip,
        payment_purpose=Payment.PaymentPurpose.CUSTOMER_RENT,
    ).filter(
        Q(recipient_type=Payment.RecipientType.BUSINESS)
        | Q(
            recipient_type=Payment.RecipientType.DRIVER,
            received_on_behalf_of_business=True,
        )
    )

    total_customer_refunds = (
        Refund.objects.filter(
            payment__in=eligible_payments
        ).aggregate(
            total=Sum("amount")
        )["total"] or zero
    )

    # Revenue is recognized only after successful completion.
    # Refunds reduce recognized revenue.
    recognized_revenue = None

    if trip.status == Trip.Status.COMPLETED:
        recognized_revenue = max(
            adjusted_rent - total_customer_refunds,
            zero,
        )

    customer_outstanding = (
        None
        if trip.status == Trip.Status.CANCELLED
        else max(adjusted_rent - customer_collected, zero)
    )

    customer_credit = max(
        customer_collected - adjusted_rent,
        zero,
    )

    # 2. Active driver payment arrangement
    active_arrangements = list(
        DriverPayment.objects.filter(
            trip=trip,
            status=DriverPayment.Status.ACTIVE,
        )[:2]
    )

    if len(active_arrangements) > 1:
        raise ValidationError(
            "Trip has multiple active driver payment arrangements. "
            "Resolve the arrangements before calculating its summary."
        )

    active_arrangement = (
        active_arrangements[0]
        if active_arrangements
        else None
    )

    driver_compensation = zero
    driver_paid = zero
    driver_payable = zero

    if active_arrangement:
        driver_summary = get_driver_payment_summary(
            driver_payment=active_arrangement
        )

        driver_compensation = driver_summary["agreed_amount"]
        driver_paid = driver_summary["total_paid"]
        driver_payable = driver_summary["remaining_payable"]

    # 3. Actual cash paid to drivers across all arrangements.
    # Includes payments from superseded arrangements.
    all_driver_payments = (
        DriverPaymentTransaction.objects.filter(
            driver_payment__trip=trip
        ).aggregate(
            total=Sum("amount")
        )["total"] or zero
    )

    # 4. Earned commissions payable by the business
    earned_business_commissions = Commission.objects.filter(
        trip=trip,
        business=trip.business,
        status=Commission.Status.EARNED,
        payer_type=Commission.PayerType.BUSINESS,
    )

    broker_commissions = earned_business_commissions.filter(
        commission_type=Commission.CommissionType.BROKER
    )

    platform_commissions = earned_business_commissions.filter(
        commission_type=Commission.CommissionType.PLATFORM
    )

    broker_commission = sum(
        (
            get_adjusted_commission_amount(
                commission=commission
            )
            for commission in broker_commissions
        ),
        zero,
    )

    platform_commission = sum(
        (
            get_adjusted_commission_amount(
                commission=commission
            )
            for commission in platform_commissions
        ),
        zero,
    )

    business_commission_cost = (
        broker_commission + platform_commission
    )

    # 5. Reuse Module 6 approved-expense calculation
    approved_expenses = get_total_approved_trip_expenses(
        trip=trip
    )

    # 6. Separate recognized costs from future commitments.
    # Approved expenses are recorded costs.
    # Earned business commissions are recognized costs.
    # Driver compensation is recognized as a cost only on completion.
    recognized_driver_cost = (
        driver_compensation
        if trip.status == Trip.Status.COMPLETED
        else zero
    )

    recognized_total_cost = (
        recognized_driver_cost
        + business_commission_cost
        + approved_expenses
    )

    # Driver compensation on unfinished trips is a commitment,
    # not yet a recognized completed-trip cost.
    committed_driver_compensation = (
        driver_compensation
        if trip.status in [
            Trip.Status.DRAFT,
            Trip.Status.ASSIGNED,
            Trip.Status.IN_PROGRESS,
        ]
        else zero
    )

    # 7. Calculate profit only for completed trips.
    net_profit = None

    if trip.status == Trip.Status.COMPLETED:
        net_profit = (
            recognized_revenue - recognized_total_cost
        )

    # 8. Cancellation impact
    cancellation_impact = None

    if trip.status == Trip.Status.CANCELLED:
        cancellation_impact = {
            "approved_expenses": approved_expenses,
            "earned_business_commissions": business_commission_cost,
            "driver_payments_made": all_driver_payments,
            "customer_refunds": total_customer_refunds,
            "known_business_costs": (
                approved_expenses + business_commission_cost
            ),
        }

    return {
        "trip_id": trip.id,
        "trip_status": trip.status,

        "customer": {
            "agreed_rent": original_rent,
            "original_agreed_rent": original_rent,
            "adjusted_rent": adjusted_rent,
            "net_collections": customer_collected,
            "total_refunds": total_customer_refunds,
            "recognized_revenue": recognized_revenue,
            "outstanding": customer_outstanding,
            "customer_credit": customer_credit,
        },

        "driver": {
            "agreed_compensation": driver_compensation,
            "paid_under_active_arrangement": driver_paid,
            "remaining_payable": driver_payable,
            "payments_across_all_arrangements": all_driver_payments,
            "recognized_driver_cost": recognized_driver_cost,
            "committed_compensation": committed_driver_compensation,
        },

        "commissions": {
            "broker": broker_commission,
            "platform": platform_commission,
            "total_business_commission_cost": (
                business_commission_cost
            ),
        },

        "expenses": {
            "approved_total": approved_expenses,
        },

        "profitability": {
            "recognized_revenue": recognized_revenue,
            "total_trip_cost": recognized_total_cost,
            "net_profit": net_profit,
        },

        "cancellation_impact": cancellation_impact,
    }


@transaction.atomic
def create_rent_adjustment(*, owner, trip_id, amount_delta, reason):
    """
    Record an authorized rent correction.

    Positive amount_delta increases rent.
    Negative amount_delta decreases rent.
    """

    try:
        trip = (
            Trip.objects.select_for_update()
            .select_related("business")
            .get(
                id=trip_id,
                business__owner=owner,
            )
        )
    except Trip.DoesNotExist:
        raise ValidationError(
            "Trip not found or you do not have permission to access it."
        )

    if not trip.business.is_active:
        raise ValidationError(
            "Cannot adjust rent for an inactive business."
        )

    if amount_delta is None:
        raise ValidationError("Adjustment amount is required.")

    adjustment = FinancialAdjustment(
        trip=trip,
        business=trip.business,
        adjustment_type=(
            FinancialAdjustment.AdjustmentType.RENT_CORRECTION
        ),
        amount_delta=amount_delta,
        reason=reason,
        recorded_by=owner,
    )

    adjustment.full_clean()
    adjustment.save()
    write_financial_audit(
    owner=owner,
    trip=trip,
    action=FinancialAuditLog.Action.RENT_ADJUSTMENT_CREATED,
    target_type=FinancialAuditLog.TargetType.FINANCIAL_ADJUSTMENT,
    target_id=adjustment.id,
    after_data={
        "amount_delta": str(adjustment.amount_delta),
        "adjustment_type": adjustment.adjustment_type,
    },
    reason=adjustment.reason,
)
    return adjustment


@transaction.atomic
def create_commission_adjustment(
    *,
    owner,
    commission_id,
    amount_delta,
    reason,
):
    """
    Record an authorized correction to an existing commission.

    Positive amount_delta increases commission cost.
    Negative amount_delta decreases commission cost.
    """

    # Find the trip first, while checking business ownership.
    trip_id = (
        Commission.objects.filter(
            id=commission_id,
            business__owner=owner,
        )
        .values_list("trip_id", flat=True)
        .first()
    )

    if trip_id is None:
        raise ValidationError(
            "Commission not found or you do not have permission to access it."
        )

    # Lock Trip first to maintain the financial service lock order.
    try:
        trip = (
            Trip.objects.select_for_update()
            .select_related("business")
            .get(
                id=trip_id,
                business__owner=owner,
            )
        )
    except Trip.DoesNotExist:
        raise ValidationError(
            "Trip not found or you do not have permission to access it."
        )

    # Lock the original Commission after the Trip.
    try:
        commission = (
            Commission.objects.select_for_update()
            .get(
                id=commission_id,
                trip=trip,
                business=trip.business,
            )
        )
    except Commission.DoesNotExist:
        raise ValidationError("Commission not found.")

    if not trip.business.is_active:
        raise ValidationError(
            "Cannot adjust commission for an inactive business."
        )

    adjustment = FinancialAdjustment(
        trip=trip,
        business=trip.business,
        commission=commission,
        adjustment_type=(
            FinancialAdjustment.AdjustmentType.COMMISSION_CORRECTION
        ),
        amount_delta=amount_delta,
        reason=reason,
        recorded_by=owner,
    )

    adjustment.full_clean()
    adjustment.save()
    write_financial_audit(
    owner=owner,
    trip=trip,
    action=FinancialAuditLog.Action.COMMISSION_ADJUSTMENT_CREATED,
    target_type=FinancialAuditLog.TargetType.FINANCIAL_ADJUSTMENT,
    target_id=adjustment.id,
    after_data={
        "amount_delta": str(adjustment.amount_delta),
        "adjustment_type": adjustment.adjustment_type,
        "commission_id": str(commission.id),
    },
    reason=adjustment.reason,
)
    return adjustment
