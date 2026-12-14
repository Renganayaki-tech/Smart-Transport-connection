import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Expense(models.Model):
    
    class Category(models.TextChoices):
        FUEL = "FUEL", "Fuel"
        TOLL = "TOLL", "Toll"
        FOOD = "FOOD", "Food"
        DRIVER_BATA = "DRIVER_BATA", "Driver Bata"
        LOADING_UNLOADING = "LOADING_UNLOADING", "Loading / Unloading"
        MAINTENANCE = "MAINTENANCE", "Vehicle Repair"
        PARKING = "PARKING", "Parking"
        OTHER = "OTHER", "Miscellaneous"

    class PaymentMethod(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI = "UPI", "UPI"
        CARD = "CARD", "Card"
        BANK_TRANSFER = "BANK_TRANSFER", "Bank Transfer"
        OTHER = "OTHER", "Other"

    class PaidBy(models.TextChoices):
        OWNER = "OWNER", "Owner"
        DRIVER = "DRIVER", "Driver"
        BUSINESS = "BUSINESS", "Business"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="expenses",
    )

    claim = models.ForeignKey(
        "expenses.ExpenseClaim",
        on_delete=models.PROTECT,
        related_name="items",
        null=True,
        blank=True,
    )

    trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.PROTECT,
        related_name="expenses",
        null=True,
        blank=True,
    )

    category = models.CharField(
        max_length=20,
        choices=Category.choices,
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    expense_date = models.DateField()

    description = models.TextField(blank=True)

    payment_method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
    )

    paid_by = models.CharField(
        max_length=10,
        choices=PaidBy.choices,
    )

    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_expenses",
    )

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )

    receipt = models.FileField(
        upload_to="expenses/receipts/",
        blank=True,
        null=True,
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_expenses",
        null=True,
        blank=True,
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    rejection_reason = models.TextField(blank=True)

    withdrawn_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="withdrawn_expenses",
        null=True,
        blank=True,
    )

    withdrawn_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    withdrawal_reason = models.TextField(blank=True)

    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cancelled_expenses",
        null=True,
        blank=True,
    )

    cancelled_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    cancellation_reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="expense_amount_must_be_positive",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        # An expense date cannot be in the future.
        if self.expense_date:
            if self.expense_date > timezone.localdate():
                errors["expense_date"] = (
                    "Expense date cannot be in the future."
                )

        # A trip-linked expense must belong to the same business.
        if self.trip_id and self.business_id:
            if self.trip.business_id != self.business_id:
                errors["trip"] = (
                    "The selected trip must belong to this business."
                )

        # Approval and rejection require reviewer information.
        if self.status in [
            self.Status.APPROVED,
            self.Status.REJECTED,
        ]:
            if not self.reviewed_by_id:
                errors["reviewed_by"] = (
                    "A reviewer is required for this expense status."
                )

            if not self.reviewed_at:
                errors["reviewed_at"] = (
                    "Review date and time are required."
                )

        # Rejected expenses must have a reason.
        if self.status == self.Status.REJECTED:
            if not self.rejection_reason.strip():
                errors["rejection_reason"] = (
                    "A rejection reason is required."
                )

        # Other statuses must not contain a rejection reason.
        elif self.rejection_reason:
            errors["rejection_reason"] = (
                "Only rejected expenses can have a rejection reason."
            )

        # Withdrawn expenses require withdrawal information.
        if self.status == self.Status.WITHDRAWN:
            if not self.withdrawn_by_id:
                errors["withdrawn_by"] = (
                    "The user who withdrew the expense is required."
                )

            if not self.withdrawn_at:
                errors["withdrawn_at"] = (
                    "Withdrawal date and time are required."
                )

        # Non-withdrawn expenses cannot contain withdrawal metadata.
        else:
            if self.withdrawn_by_id or self.withdrawn_at:
                errors["withdrawn_by"] = (
                    "Only withdrawn expenses can have withdrawal metadata."
                )

            if self.withdrawal_reason:
                errors["withdrawal_reason"] = (
                    "Only withdrawn expenses can have a withdrawal reason."
                )

        # Cancelled expenses require cancellation information.
        if self.status == self.Status.CANCELLED:
            if not self.cancelled_by_id:
                errors["cancelled_by"] = (
                    "The user who cancelled the expense is required."
                )

            if not self.cancelled_at:
                errors["cancelled_at"] = (
                    "Cancellation date and time are required."
                )

            if not self.cancellation_reason.strip():
                errors["cancellation_reason"] = (
                    "A cancellation reason is required."
                )

        # Other statuses cannot contain cancellation metadata.
        else:
            if self.cancelled_by_id or self.cancelled_at:
                errors["cancelled_by"] = (
                    "Only cancelled expenses can have cancellation metadata."
                )

            if self.cancellation_reason:
                errors["cancellation_reason"] = (
                    "Only cancelled expenses can have a cancellation reason."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.get_category_display()} - "
            f"₹{self.amount} - "
            f"{self.get_status_display()}"
        )


class ExpenseClaim(models.Model):
    """One driver-submitted claim grouping expense lines for a trip."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(
        "businesses.Business", on_delete=models.PROTECT, related_name="expense_claims"
    )
    trip = models.ForeignKey(
        "trips.Trip", on_delete=models.PROTECT, related_name="expense_claims"
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="expense_claims"
    )
    expense_date = models.DateField()
    payment_method = models.CharField(max_length=20, choices=Expense.PaymentMethod.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviewed_expense_claims",
        null=True, blank=True
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Trip expense claim {self.id} - {self.get_status_display()}"


class ExpenseReimbursement(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    expense = models.ForeignKey(
        Expense,
        on_delete=models.PROTECT,
        related_name="reimbursements",
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    payment_date = models.DateField()

    payment_method = models.CharField(
        max_length=20,
        choices=Expense.PaymentMethod.choices,
    )

    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="expense_reimbursements_recorded",
    )

    reference_note = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["payment_date", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="reimbursement_amount_must_be_positive",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.payment_date:
            if self.payment_date > timezone.localdate():
                errors["payment_date"] = (
                    "Reimbursement date cannot be in the future."
                )

        if self.expense_id:
            if self.expense.status != Expense.Status.APPROVED:
                errors["expense"] = (
                    "Only approved expenses can be reimbursed."
                )

            if self.expense.paid_by != Expense.PaidBy.DRIVER:
                errors["expense"] = (
                    "Only driver-paid expenses are eligible for reimbursement."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        # Reimbursement payment records must not be edited.
        if not self._state.adding:
            raise ValidationError(
                "Reimbursement records cannot be edited."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Reimbursement records cannot be deleted."
        )

    def __str__(self):
        return f"Reimbursement - ₹{self.amount}"


class ExpenseAuditLog(models.Model):

    class Action(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        UPDATED = "UPDATED", "Updated"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"
        REIMBURSEMENT_RECORDED = (
            "REIMBURSEMENT_RECORDED",
            "Reimbursement Recorded",
        )
        FINANCIAL_ADJUSTMENT = (
            "FINANCIAL_ADJUSTMENT",
            "Financial Adjustment",
        )

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    expense = models.ForeignKey(
        Expense,
        on_delete=models.PROTECT,
        related_name="audit_logs",
    )

    action = models.CharField(
        max_length=30,
        choices=Action.choices,
    )

    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="expense_audit_actions",
    )

    previous_status = models.CharField(
        max_length=10,
        choices=Expense.Status.choices,
        null=True,
        blank=True,
    )

    new_status = models.CharField(
        max_length=10,
        choices=Expense.Status.choices,
        null=True,
        blank=True,
    )

    reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        # Audit records are append-only.
        if not self._state.adding:
            raise ValidationError(
                "Audit log records cannot be edited."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Audit log records cannot be deleted."
        )

    def __str__(self):
        return (
            f"{self.get_action_display()} - "
            f"{self.expense_id}"
        )
