import uuid
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, F
from django.utils import timezone

from django.db.models import Sum


class Commission(models.Model):

    class CommissionType(models.TextChoices):
        BROKER = "BROKER", "Broker"
        PLATFORM = "PLATFORM", "Platform"

    class CalculationMethod(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED = "FIXED", "Fixed Amount"

    class PayerType(models.TextChoices):
        BUSINESS = "BUSINESS", "Business"
        DRIVER = "DRIVER", "Driver"
        OTHER = "OTHER", "Other"

    class RecipientType(models.TextChoices):
        BROKER = "BROKER", "Broker"
        PLATFORM = "PLATFORM", "Platform"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        EARNED = "EARNED", "Earned"
        CANCELLED = "CANCELLED", "Cancelled"

    # Unique commission ID
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    # Related trip and business
    trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.PROTECT,
        related_name="commissions",
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="commissions",
    )

    # Commission type
    commission_type = models.CharField(
        max_length=10,
        choices=CommissionType.choices,
    )

    # Calculation method
    calculation_method = models.CharField(
        max_length=10,
        choices=CalculationMethod.choices,
    )

    percentage_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )

    fixed_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )

    # Snapshot of rent and calculated commission
    calculation_base = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    calculated_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    # Who pays the commission?
    payer_type = models.CharField(
        max_length=10,
        choices=PayerType.choices,
        default=PayerType.BUSINESS,
    )

    payer_driver = models.ForeignKey(
        "drivers.DriverProfile",
        on_delete=models.PROTECT,
        related_name="commissions_to_pay",
        null=True,
        blank=True,
    )

    payer_name = models.CharField(
        max_length=150,
        blank=True,
    )

    # Who receives the commission?
    recipient_type = models.CharField(
        max_length=10,
        choices=RecipientType.choices,
    )

    recipient_name = models.CharField(
        max_length=150,
        blank=True,
    )

    recipient_contact = models.CharField(
        max_length=30,
        blank=True,
    )

    # Commission lifecycle
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )

    assigned_at = models.DateTimeField(
        default=timezone.now,
    )

    earned_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_commissions",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            # One commission of each type per trip
            models.UniqueConstraint(
                fields=["trip", "commission_type"],
                name="unique_trip_commission_type",
            ),

            # Calculation base must be positive
            models.CheckConstraint(
                condition=Q(calculation_base__gt=0),
                name="commission_base_must_be_positive",
            ),

            # Calculated amount must be positive
            models.CheckConstraint(
                condition=Q(calculated_amount__gt=0),
                name="commission_amount_must_be_positive",
            ),

            # Driver payer must have a driver selected
            models.CheckConstraint(
                condition=(
                    Q(
                        payer_type="DRIVER",
                        payer_driver__isnull=False,
                    )
                    |
                    (
                        ~Q(payer_type="DRIVER")
                        & Q(payer_driver__isnull=True)
                    )
                ),
                name="commission_payer_driver_consistent",
            ),

            # Validate percentage/fixed calculation fields
            models.CheckConstraint(
                condition=(
                    Q(
                        calculation_method="PERCENTAGE",
                        percentage_rate__gt=0,
                        percentage_rate__lte=100,
                        fixed_amount__isnull=True,
                    )
                    |
                    Q(
                        calculation_method="FIXED",
                        percentage_rate__isnull=True,
                        fixed_amount__gt=0,
                        fixed_amount__lte=F("calculation_base"),
                    )
                ),
                name="commission_method_value_valid",
            ),

            # Earned commission must have earned_at timestamp
            models.CheckConstraint(
                condition=(
                    Q(
                        status="EARNED",
                        earned_at__isnull=False,
                    )
                    |
                    (
                        ~Q(status="EARNED")
                        & Q(earned_at__isnull=True)
                    )
                ),
                name="commission_earned_time_consistent",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        # 1. Business must match Trip
        if self.trip_id and self.business_id:
            if self.trip.business_id != self.business_id:
                errors["business"] = (
                    "Commission business must match the trip business."
                )

        # 2. Validate commission recipient
        if self.commission_type == self.CommissionType.BROKER:

            if self.recipient_type != self.RecipientType.BROKER:
                errors["recipient_type"] = (
                    "Broker commission must have a broker recipient."
                )

            if not (self.recipient_name or "").strip():
                errors["recipient_name"] = (
                    "Broker name is required for broker commission."
                )

        elif self.commission_type == self.CommissionType.PLATFORM:

            if self.recipient_type != self.RecipientType.PLATFORM:
                errors["recipient_type"] = (
                    "Platform commission must have a platform recipient."
                )

        # 3. Validate payer details
        if self.payer_type == self.PayerType.DRIVER:

            if not self.payer_driver_id:
                errors["payer_driver"] = (
                    "A driver must be selected when payer type is DRIVER."
                )

        elif self.payer_driver_id:
            errors["payer_driver"] = (
                "A payer driver can only be supplied when payer type is DRIVER."
            )

        if self.payer_type == self.PayerType.OTHER:

            if not (self.payer_name or "").strip():
                errors["payer_name"] = (
                    "Payer name is required when payer type is OTHER."
                )

        # 4. Validate calculation method
        if self.calculation_method == self.CalculationMethod.PERCENTAGE:

            if self.percentage_rate is None:
                errors["percentage_rate"] = (
                    "Percentage rate is required."
                )

            elif not (
                Decimal("0")
                < self.percentage_rate
                <= Decimal("100")
            ):
                errors["percentage_rate"] = (
                    "Percentage must be greater than 0 and at most 100."
                )

            if self.fixed_amount is not None:
                errors["fixed_amount"] = (
                    "Fixed amount must be empty for percentage commission."
                )

            if (
                self.percentage_rate is not None
                and self.calculation_base is not None
                and self.calculated_amount is not None
            ):
                expected_amount = (
                    self.calculation_base
                    * self.percentage_rate
                    / Decimal("100")
                ).quantize(
                    Decimal("0.01"),
                    rounding=ROUND_HALF_UP,
                )

                if self.calculated_amount != expected_amount:
                    errors["calculated_amount"] = (
                        f"Expected commission amount is {expected_amount}."
                    )

        elif self.calculation_method == self.CalculationMethod.FIXED:

            if self.fixed_amount is None:
                errors["fixed_amount"] = (
                    "Fixed amount is required."
                )

            elif self.fixed_amount <= Decimal("0"):
                errors["fixed_amount"] = (
                    "Fixed amount must be greater than zero."
                )

            if (
                self.fixed_amount is not None
                and self.calculation_base is not None
                and self.fixed_amount > self.calculation_base
            ):
                errors["fixed_amount"] = (
                    "Fixed commission cannot exceed the calculation base."
                )

            if self.percentage_rate is not None:
                errors["percentage_rate"] = (
                    "Percentage rate must be empty for fixed commission."
                )

            if (
                self.fixed_amount is not None
                and self.calculated_amount is not None
                and self.calculated_amount != self.fixed_amount
            ):
                errors["calculated_amount"] = (
                    "Calculated amount must equal fixed amount."
                )

        else:
            errors["calculation_method"] = (
                "Invalid commission calculation method."
            )

        # 5. Validate positive calculation base
        if (
            self.calculation_base is not None
            and self.calculation_base <= Decimal("0")
        ):
            errors["calculation_base"] = (
                "Calculation base must be greater than zero."
            )

        # 6. Validate positive calculated amount
        if (
            self.calculated_amount is not None
            and self.calculated_amount <= Decimal("0")
        ):
            errors["calculated_amount"] = (
                "Calculated amount must be greater than zero."
            )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.get_commission_type_display()} commission "
            f"for trip {self.trip_id}"
        )



class Payment(models.Model):

    class PaymentPurpose(models.TextChoices):
        CUSTOMER_RENT = "CUSTOMER_RENT", "Customer Rent"

    class PaymentMethod(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI = "UPI", "UPI"
        BANK_TRANSFER = "BANK_TRANSFER", "Bank Transfer"
        CHEQUE = "CHEQUE", "Cheque"
        OTHER = "OTHER", "Other"

    class RecipientType(models.TextChoices):
        BUSINESS = "BUSINESS", "Business"
        DRIVER = "DRIVER", "Driver"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.PROTECT,
        related_name="payments",
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="payments",
    )

    payment_purpose = models.CharField(
        max_length=20,
        choices=PaymentPurpose.choices,
        default=PaymentPurpose.CUSTOMER_RENT,
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    payment_date = models.DateField(
        default=timezone.localdate,
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
    )

    payer_name = models.CharField(
        max_length=150,
        blank=True,
    )

    payer_contact = models.CharField(
        max_length=30,
        blank=True,
    )

    recipient_type = models.CharField(
        max_length=10,
        choices=RecipientType.choices,
    )

    recipient_driver = models.ForeignKey(
        "drivers.DriverProfile",
        on_delete=models.PROTECT,
        related_name="received_trip_payments",
        null=True,
        blank=True,
    )

    recipient_name = models.CharField(
        max_length=150,
        blank=True,
    )

    received_on_behalf_of_business = models.BooleanField(
        default=False,
    )

    reference = models.CharField(
        max_length=100,
        blank=True,
    )

    notes = models.TextField(
        blank=True,
    )

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_payments",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["-payment_date", "-created_at"]

        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="payment_amount_must_be_positive",
            ),

            models.CheckConstraint(
                condition=(
                    Q(
                        recipient_type="DRIVER",
                        recipient_driver__isnull=False,
                    )
                    |
                    (
                        ~Q(recipient_type="DRIVER")
                        & Q(recipient_driver__isnull=True)
                    )
                ),
                name="payment_recipient_driver_consistent",
            ),

            models.CheckConstraint(
                condition=(
                    Q(received_on_behalf_of_business=False)
                    |
                    Q(recipient_type="DRIVER")
                ),
                name="payment_business_receipt_flag_valid",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        # 1. Business must match the Trip.
        if self.trip_id and self.business_id:
            if self.trip.business_id != self.business_id:
                errors["business"] = (
                    "Payment business must match the trip business."
                )

        # 2. Validate payment purpose.
        if self.payment_purpose != self.PaymentPurpose.CUSTOMER_RENT:
            errors["payment_purpose"] = (
                "Unsupported payment purpose."
            )

        # 3. Validate recipient details.
        if self.recipient_type == self.RecipientType.DRIVER:
            if not self.recipient_driver_id:
                errors["recipient_driver"] = (
                    "Select a driver when recipient type is DRIVER."
                )

        elif self.recipient_driver_id:
            errors["recipient_driver"] = (
                "A recipient driver can only be supplied "
                "when recipient type is DRIVER."
            )

        if self.recipient_type == self.RecipientType.OTHER:
            if not (self.recipient_name or "").strip():
                errors["recipient_name"] = (
                    "Recipient name is required when recipient type is OTHER."
                )

        # 4. Only a driver can receive money on behalf of the business.
        if (
            self.received_on_behalf_of_business
            and self.recipient_type != self.RecipientType.DRIVER
        ):
            errors["received_on_behalf_of_business"] = (
                "This option is only valid when a driver receives the payment."
            )

        # 5. Validate positive amount.
        if self.amount is not None and self.amount <= Decimal("0"):
            errors["amount"] = "Payment amount must be greater than zero."

        if errors:
            raise ValidationError(errors)
        
    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(
                "Payments are immutable. Create a correction record instead."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Payments cannot be deleted."
        )

    def __str__(self):
        return (
            f"Payment of {self.amount} for trip {self.trip_id}"
        )



class Refund(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    payment = models.ForeignKey(
        Payment,
        on_delete=models.PROTECT,
        related_name="refunds",
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    refund_date = models.DateField(
        default=timezone.localdate,
    )

    refund_method = models.CharField(
        max_length=20,
        choices=Payment.PaymentMethod.choices,
    )

    reason = models.TextField()

    reference = models.CharField(
        max_length=100,
        blank=True,
    )

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_refunds",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["-refund_date", "-created_at"]

        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="refund_amount_positive",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.amount is None or self.amount <= 0:
            errors["amount"] = "Refund amount must be greater than zero."

        if self.payment_id and self.amount and self.amount > 0:
            previous_refunds = Refund.objects.filter(
                payment_id=self.payment_id
            )

            if self.pk:
                previous_refunds = previous_refunds.exclude(pk=self.pk)

            already_refunded = (
                previous_refunds.aggregate(
                    total=Sum("amount")
                )["total"]
                or Decimal("0.00")
            )

            if already_refunded + self.amount > self.payment.amount:
                errors["amount"] = (
                    "Total refunds cannot exceed the original payment."
                )

        if not (self.reason or "").strip():
            errors["reason"] = "A refund reason is required."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(
                "Refunds are immutable. Create a correction record instead."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Refunds cannot be deleted."
        )
    def __str__(self):
        return f"Refund ₹{self.amount} for Payment {self.payment_id}"



class DriverPayment(models.Model):

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        SUPERSEDED = "SUPERSEDED", "Superseded"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.PROTECT,
        related_name="driver_payment_arrangements",
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="driver_payment_arrangements",
    )

    driver = models.ForeignKey(
        "drivers.DriverProfile",
        on_delete=models.PROTECT,
        related_name="trip_payment_arrangements",
    )

    version = models.PositiveIntegerField(default=1)

    agreed_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.ACTIVE,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_driver_payment_arrangements",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["trip", "version"],
                name="unique_trip_driver_payment_version",
            ),
            models.CheckConstraint(
                condition=Q(agreed_amount__gt=0),
                name="driver_agreed_payment_positive",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.trip_id and self.business_id:
            if self.trip.business_id != self.business_id:
                errors["business"] = (
                    "Business must match the trip's business."
                )

        if (
    self.status == self.Status.ACTIVE
    and self.trip_id
    and self.driver_id
    ):
            if self.trip.driver_id != self.driver_id:
                errors["driver"] = (
                    "An active driver payment arrangement must match "
                    "the driver currently assigned to the trip."
                )

        if self.agreed_amount is not None:
            if self.agreed_amount <= Decimal("0.00"):
                errors["agreed_amount"] = (
                    "Agreed driver payment must be greater than zero."
                )

        if self.version < 1:
            errors["version"] = "Version must be at least 1."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.full_clean()
            return super().save(*args, **kwargs)

        try:
            previous = type(self).objects.get(pk=self.pk)
        except type(self).DoesNotExist:
            raise ValidationError(
                "Driver payment arrangement no longer exists."
            )

        immutable_fields = [
            "trip_id",
            "business_id",
            "driver_id",
            "version",
            "agreed_amount",
            "created_by_id",
            "created_at",
        ]

        for field in immutable_fields:
            if getattr(previous, field) != getattr(self, field):
                raise ValidationError(
                    f"{field} cannot be changed after creation."
                )

        update_fields = kwargs.get("update_fields")

        if (
            previous.status != self.Status.ACTIVE
            or self.status != self.Status.SUPERSEDED
            or update_fields is None
            or set(update_fields) != {"status"}
        ):
            raise ValidationError(
                "Only ACTIVE to SUPERSEDED status transition is allowed."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Driver payment arrangements cannot be deleted."
        )

    def __str__(self):
        return (
            f"Driver payment ₹{self.agreed_amount} "
            f"for trip {self.trip_id} "
            f"(Version {self.version})"
        )


    
class DriverPaymentTransaction(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    driver_payment = models.ForeignKey(
        DriverPayment,
        on_delete=models.PROTECT,
        related_name="transactions",
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    payment_date = models.DateField(
        default=timezone.localdate,
    )

    payment_method = models.CharField(
        max_length=20,
        choices=Payment.PaymentMethod.choices,
    )

    reference = models.CharField(
        max_length=100,
        blank=True,
    )

    notes = models.TextField(blank=True)

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_driver_payments",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-payment_date", "-created_at"]

        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="driver_payment_transaction_positive",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.amount is not None and self.amount <= Decimal("0.00"):
            errors["amount"] = (
                "Payment amount must be greater than zero."
            )

        if self.driver_payment_id and self.amount is not None:
            previous_transactions = (
                DriverPaymentTransaction.objects.filter(
                    driver_payment_id=self.driver_payment_id
                )
            )

            if self.pk:
                previous_transactions = previous_transactions.exclude(
                    pk=self.pk
                )

            already_paid = (
                previous_transactions.aggregate(
                    total=Sum("amount")
                )["total"]
                or Decimal("0.00")
            )

            if (
                already_paid + self.amount
                > self.driver_payment.agreed_amount
            ):
                errors["amount"] = (
                    "Total driver payments cannot exceed "
                    "the agreed compensation."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(
                "Driver payment transactions are immutable. "
                "Create a correction record instead."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Driver payment transactions cannot be deleted."
        )

    def __str__(self):
        return (
            f"Driver payment transaction ₹{self.amount} "
            f"for arrangement {self.driver_payment_id}"
        )


class Settlement(models.Model):
    """
    Records reconciliation of an existing financial transaction.

    A settlement does not create a new payment or change financial
    balances. It references either a customer Payment or a
    DriverPaymentTransaction.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="settlements",
    )

    trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.PROTECT,
        related_name="settlements",
    )

    payment = models.ForeignKey(
        "financials.Payment",
        on_delete=models.PROTECT,
        related_name="settlement",
        null=True,
        blank=True,
    )

    driver_payment_transaction = models.ForeignKey(
        "financials.DriverPaymentTransaction",
        on_delete=models.PROTECT,
        related_name="settlement",
        null=True,
        blank=True,
    )

    settled_on = models.DateField(
        default=timezone.localdate,
    )

    reference = models.CharField(
        max_length=100,
        blank=True,
    )

    notes = models.TextField(
        blank=True,
    )

    recorded_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="recorded_settlements",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["-settled_on", "-created_at"]

        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(payment__isnull=False, driver_payment_transaction__isnull=True)
                    | Q(payment__isnull=True, driver_payment_transaction__isnull=False)
                ),
                name="settlement_exactly_one_transaction",
            ),

            models.UniqueConstraint(
                fields=["payment"],
                name="unique_settlement_per_customer_payment",
            ),

            models.UniqueConstraint(
                fields=["driver_payment_transaction"],
                name="unique_settlement_per_driver_transaction",
            ),
        ]

    def clean(self):
        super().clean()

        # Exactly one transaction must be linked.
        if bool(self.payment_id) == bool(
            self.driver_payment_transaction_id
        ):
            raise ValidationError(
                "A settlement must reference exactly one transaction."
            )

        # Validate customer Payment relationship.
        if self.payment_id:
            if self.payment.trip_id != self.trip_id:
                raise ValidationError(
                    {"payment": "Payment must belong to this trip."}
                )

            if self.payment.business_id != self.business_id:
                raise ValidationError(
                    {"payment": "Payment must belong to this business."}
                )

        # Validate driver payment relationship.
        if self.driver_payment_transaction_id:
            driver_payment = (
                self.driver_payment_transaction.driver_payment
            )

            if driver_payment.trip_id != self.trip_id:
                raise ValidationError(
                    {
                        "driver_payment_transaction":
                        "Driver payment must belong to this trip."
                    }
                )

            if driver_payment.business_id != self.business_id:
                raise ValidationError(
                    {
                        "driver_payment_transaction":
                        "Driver payment must belong to this business."
                    }
                )

    def save(self, *args, **kwargs):
        # Allow creation, but prevent normal updates.
        if not self._state.adding:
            raise ValidationError(
                "Settlements are immutable. Create an authorized "
                "correction record instead."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Settlements cannot be deleted."
        )

    def __str__(self):
        if self.payment_id:
            transaction_type = "Customer Payment"
            transaction_id = self.payment_id
        else:
            transaction_type = "Driver Payment"
            transaction_id = self.driver_payment_transaction_id

        return (
            f"{transaction_type} Settlement - "
            f"{transaction_id}"
        )



class FinancialAdjustment(models.Model):
    """
    Stores authorized corrections to rent or commission amounts.

    Original Trip and Commission records are never overwritten.
    Every correction is a separate, permanent record.
    """

    class AdjustmentType(models.TextChoices):
        RENT_CORRECTION = "RENT_CORRECTION", "Rent Correction"
        COMMISSION_CORRECTION = (
            "COMMISSION_CORRECTION",
            "Commission Correction",
        )

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.PROTECT,
        related_name="financial_adjustments",
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="financial_adjustments",
    )

    # Required only for commission corrections.
    commission = models.ForeignKey(
        Commission,
        on_delete=models.PROTECT,
        related_name="financial_adjustments",
        null=True,
        blank=True,
    )

    adjustment_type = models.CharField(
        max_length=25,
        choices=AdjustmentType.choices,
    )

    # Positive = increase; negative = decrease.
    amount_delta = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    reason = models.TextField()

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_financial_adjustments",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.CheckConstraint(
                condition=~Q(amount_delta=0),
                name="financial_adjustment_nonzero",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        # 1. Validate business and trip relationship.
        if self.trip_id and self.business_id:
            if self.trip.business_id != self.business_id:
                errors["business"] = (
                    "Business must match the trip's business."
                )

        # 2. Validate adjustment reason.
        if not (self.reason or "").strip():
            errors["reason"] = "An adjustment reason is required."

        # 3. Validate non-zero adjustment.
        if self.amount_delta is None or self.amount_delta == 0:
            errors["amount_delta"] = (
                "Adjustment amount must not be zero."
            )

        # 4. Calculate existing corrections, excluding this record
        # when validating an existing instance.
        existing = FinancialAdjustment.objects.all()

        if self.pk:
            existing = existing.exclude(pk=self.pk)

        if (
            self.adjustment_type == self.AdjustmentType.RENT_CORRECTION
        ):
            if self.commission_id:
                errors["commission"] = (
                    "Rent corrections must not reference a commission."
                )

            if self.trip_id and self.amount_delta is not None:
                previous_delta = (
                    existing.filter(
                        trip_id=self.trip_id,
                        adjustment_type=self.AdjustmentType.RENT_CORRECTION,
                    ).aggregate(total=Sum("amount_delta"))["total"]
                    or Decimal("0.00")
                )

                adjusted_rent = (
                    self.trip.agreed_rent
                    + previous_delta
                    + self.amount_delta
                )

                if adjusted_rent < Decimal("0.00"):
                    errors["amount_delta"] = (
                        "Adjusted rent cannot be negative."
                    )

        elif (
            self.adjustment_type
            == self.AdjustmentType.COMMISSION_CORRECTION
        ):
            if not self.commission_id:
                errors["commission"] = (
                    "Select the commission being corrected."
                )

            elif self.trip_id and self.business_id:
                if (
                    self.commission.trip_id != self.trip_id
                    or self.commission.business_id != self.business_id
                ):
                    errors["commission"] = (
                        "Commission must belong to this trip and business."
                    )

                if self.commission.status == Commission.Status.CANCELLED:
                    errors["commission"] = (
                        "A cancelled commission cannot be adjusted."
                    )

                if self.amount_delta is not None:
                    previous_delta = (
                        existing.filter(
                            commission_id=self.commission_id,
                            adjustment_type=(
                                self.AdjustmentType.COMMISSION_CORRECTION
                            ),
                        ).aggregate(total=Sum("amount_delta"))["total"]
                        or Decimal("0.00")
                    )

                    adjusted_commission = (
                        self.commission.calculated_amount
                        + previous_delta
                        + self.amount_delta
                    )

                    if adjusted_commission < Decimal("0.00"):
                        errors["amount_delta"] = (
                            "Adjusted commission cannot be negative."
                        )

        else:
            errors["adjustment_type"] = (
                "Select a valid adjustment type."
            )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        # Corrections are permanent records.
        if not self._state.adding:
            raise ValidationError(
                "Financial adjustments are immutable. "
                "Create another adjustment to correct this record."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Financial adjustments cannot be deleted."
        )

    def __str__(self):
        return (
            f"{self.get_adjustment_type_display()} "
            f"₹{self.amount_delta} for trip {self.trip_id}"
        )


class FinancialAuditLog(models.Model):
    """
    Append-only history of important financial operations.
    """

    class Action(models.TextChoices):
        CUSTOMER_PAYMENT_CREATED = (
            "CUSTOMER_PAYMENT_CREATED", "Customer Payment Created"
        )
        CUSTOMER_REFUND_CREATED = (
            "CUSTOMER_REFUND_CREATED", "Customer Refund Created"
        )
        DRIVER_PAYMENT_CREATED = (
            "DRIVER_PAYMENT_CREATED", "Driver Payment Created"
        )
        SETTLEMENT_CREATED = (
            "SETTLEMENT_CREATED", "Settlement Created"
        )
        RENT_ADJUSTMENT_CREATED = (
            "RENT_ADJUSTMENT_CREATED", "Rent Adjustment Created"
        )
        COMMISSION_ADJUSTMENT_CREATED = (
            "COMMISSION_ADJUSTMENT_CREATED",
            "Commission Adjustment Created",
        )
        COMMISSION_EARNED = (
            "COMMISSION_EARNED", "Commission Earned"
        )
        COMMISSION_CANCELLED = (
            "COMMISSION_CANCELLED", "Commission Cancelled"
        )
        
        COMMISSION_CREATED = (
            "COMMISSION_CREATED", "Commission Created"
    )
        DRIVER_PAYMENT_ARRANGEMENT_CREATED = (
            "DRIVER_PAYMENT_ARRANGEMENT_CREATED",
            "Driver Payment Arrangement Created",
        )
        DRIVER_PAYMENT_ARRANGEMENT_SUPERSEDED = (
            "DRIVER_PAYMENT_ARRANGEMENT_SUPERSEDED",
            "Driver Payment Arrangement Superseded",
        )
    class TargetType(models.TextChoices):
        PAYMENT = "PAYMENT", "Payment"
        REFUND = "REFUND", "Refund"
        DRIVER_PAYMENT_TRANSACTION = (
            "DRIVER_PAYMENT_TRANSACTION", "Driver Payment Transaction"
        )
        SETTLEMENT = "SETTLEMENT", "Settlement"
        FINANCIAL_ADJUSTMENT = (
            "FINANCIAL_ADJUSTMENT", "Financial Adjustment"
        )
        COMMISSION = "COMMISSION", "Commission"
        
        DRIVER_PAYMENT_ARRANGEMENT = (
            "DRIVER_PAYMENT_ARRANGEMENT",
            "Driver Payment Arrangement",
        )

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="financial_audit_logs",
    )

    trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.PROTECT,
        related_name="financial_audit_logs",
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="financial_audit_logs",
    )

    action = models.CharField(
        max_length=40,
        choices=Action.choices,
    )

    target_type = models.CharField(
        max_length=40,
        choices=TargetType.choices,
    )

    target_id = models.UUIDField()

    before_data = models.JSONField(null=True, blank=True)
    after_data = models.JSONField(null=True, blank=True)

    reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(
                "Financial audit logs cannot be modified."
            )
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Financial audit logs cannot be deleted."
        )

    def __str__(self):
        return f"{self.action} - {self.target_type} {self.target_id}"
