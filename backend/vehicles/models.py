import re
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from businesses.models import Business
from drivers.models import DriverProfile


class Vehicle(models.Model):

    class VehicleType(models.TextChoices):
        LORRY = "LORRY", "Lorry"
        MINI_TRUCK = "MINI_TRUCK", "Mini Truck"
        TRAILER = "TRAILER", "Trailer"
        CONTAINER = "CONTAINER", "Container"
        TIPPER = "TIPPER", "Tipper"
        TANKER = "TANKER", "Tanker"
        OTHER = "OTHER", "Other"

    class PermitType(models.TextChoices):
        NATIONAL = "NATIONAL", "National"
        STATE = "STATE", "State"
        LOCAL = "LOCAL", "Local"
        GOODS_CARRIAGE = "GOODS_CARRIAGE", "Goods Carriage"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    # Exactly one owner must be set: a Business or a DriverProfile.
    # Existing business-owned vehicles remain linked to their Business.
    business = models.ForeignKey(
        Business,
        on_delete=models.PROTECT,
        related_name="vehicles",
        null=True,
        blank=True,
    )

    owner_driver = models.ForeignKey(
        DriverProfile,
        on_delete=models.PROTECT,
        related_name="owned_vehicles",
        null=True,
        blank=True,
    )

    class VerificationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"
        SUSPENDED = "SUSPENDED", "Suspended"

    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
    )

    # Main Admin review metadata. Owners cannot set these through the API.
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_vehicles",
    )
    verification_reason = models.TextField(blank=True)

    # Main Admin records the required class after reviewing the vehicle.
    required_licence_class = models.CharField(
        max_length=40,
        blank=True,
    )

    vehicle_number = models.CharField(
        max_length=20,
        unique=True,
    )

    vehicle_type = models.CharField(
        max_length=20,
        choices=VehicleType.choices,
    )

    other_vehicle_type = models.CharField(
        max_length=100,
        blank=True,
    )

    load_capacity_tonnes = models.DecimalField(
        max_digits=8,
        decimal_places=2,
    )

    permit_type = models.CharField(
        max_length=20,
        choices=PermitType.choices,
        blank=True,
    )

    other_permit_type = models.CharField(
        max_length=100,
        blank=True,
    )

    insurance_provider = models.CharField(
        max_length=150,
        blank=True,
    )

    insurance_policy_number = models.CharField(
        max_length=100,
        blank=True,
    )

    insurance_expiry_date = models.DateField(
        null=True,
        blank=True,
    )

    is_active = models.BooleanField(
        default=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(business__isnull=False) & Q(owner_driver__isnull=True))
                    | (Q(business__isnull=True) & Q(owner_driver__isnull=False))
                ),
                name="vehicle_requires_exactly_one_owner",
            ),
            models.CheckConstraint(
                condition=Q(load_capacity_tonnes__gt=0),
                name="vehicle_capacity_must_be_positive",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        Q(vehicle_type="OTHER")
                        & ~Q(other_vehicle_type="")
                    )
                    |
                    (
                        ~Q(vehicle_type="OTHER")
                        & Q(other_vehicle_type="")
                    )
                ),
                name="vehicle_other_type_consistent",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        Q(permit_type="OTHER")
                        & ~Q(other_permit_type="")
                    )
                    |
                    (
                        ~Q(permit_type="OTHER")
                        & Q(other_permit_type="")
                    )
                ),
                name="vehicle_other_permit_consistent",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        Q(insurance_provider="")
                        & Q(insurance_policy_number="")
                        & Q(insurance_expiry_date__isnull=True)
                    )
                    |
                    (
                        ~Q(insurance_provider="")
                        & ~Q(insurance_policy_number="")
                        & Q(insurance_expiry_date__isnull=False)
                    )
                ),
                name="vehicle_insurance_fields_consistent",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if bool(self.business_id) == bool(self.owner_driver_id):
            errors["business"] = (
                "A vehicle must have exactly one owner: a business or a driver."
            )

        if self.verification_status == self.VerificationStatus.VERIFIED:
            # Business-owned vehicles are auto-verified when their latest RC and
            # Insurance documents are verified and valid. Driver-owned vehicles
            # still require the separate Admin vehicle-review metadata.
            if not self.business_id:
                if not self.reviewed_at:
                    errors["reviewed_at"] = "Vehicle review timestamp is required."
                if not self.reviewed_by_id or not self.reviewed_by.is_staff:
                    errors["reviewed_by"] = "Only Main Admin staff can verify a vehicle."
            elif not self.reviewed_at:
                errors["reviewed_at"] = "Required documents must have a verification timestamp."
            if self.verification_reason:
                errors["verification_reason"] = "A verified vehicle cannot have a rejection reason."
        elif self.verification_status == self.VerificationStatus.REJECTED:
            if not self.verification_reason.strip():
                errors["verification_reason"] = "Provide a reason when rejecting a vehicle."
            if not self.reviewed_at:
                errors["reviewed_at"] = "Vehicle review timestamp is required."
            # Business vehicle rejection may be derived from a rejected required
            # document. Older document records may not have a reviewer stored.
            # If a reviewer is present, it must still be a staff reviewer.
            if self.reviewed_by_id and not self.reviewed_by.is_staff:
                errors["reviewed_by"] = "Only Main Admin staff can review a vehicle."
            if not self.business_id and not self.reviewed_by_id:
                errors["reviewed_by"] = "Main Admin reviewer is required for driver-owned vehicles."
        elif self.verification_status == self.VerificationStatus.PENDING:
            if self.reviewed_at or self.reviewed_by_id or self.verification_reason:
                errors["verification_status"] = (
                    "Pending vehicles cannot contain review metadata."
                )

        # Validate and normalize the registration number.
        if self.vehicle_number:
            normalized_number = re.sub(
                r"[\s-]+",
                "",
                self.vehicle_number,
            ).upper()

            if not re.fullmatch(
                r"[A-Z0-9]+",
                normalized_number,
            ):
                errors["vehicle_number"] = (
                    "Vehicle number can contain only letters "
                    "and numbers, with optional spaces or hyphens."
                )
            elif len(normalized_number) > 20:
                errors["vehicle_number"] = (
                    "Vehicle number cannot exceed 20 characters "
                    "after normalization."
                )
            else:
                self.vehicle_number = normalized_number

        # OTHER vehicle type requires a description.
        if (
            self.vehicle_type == self.VehicleType.OTHER
            and not self.other_vehicle_type.strip()
        ):
            errors["other_vehicle_type"] = (
                "Please describe the other vehicle type."
            )

        if (
            self.vehicle_type != self.VehicleType.OTHER
            and self.other_vehicle_type.strip()
        ):
            errors["other_vehicle_type"] = (
                "This field is only allowed when vehicle type is OTHER."
            )

        # OTHER permit type requires a description.
        if (
            self.permit_type == self.PermitType.OTHER
            and not self.other_permit_type.strip()
        ):
            errors["other_permit_type"] = (
                "Please describe the other permit type."
            )

        if (
            self.permit_type != self.PermitType.OTHER
            and self.other_permit_type.strip()
        ):
            errors["other_permit_type"] = (
                "This field is only allowed when permit type is OTHER."
            )

        # Insurance details must be supplied together.
        insurance_values = [
            bool(self.insurance_provider.strip()),
            bool(self.insurance_policy_number.strip()),
            self.insurance_expiry_date is not None,
        ]

        if any(insurance_values) and not all(insurance_values):
            errors["insurance_provider"] = (
                "Provide insurance provider, policy number, "
                "and expiry date together."
            )

        if self.load_capacity_tonnes is not None:
            if self.load_capacity_tonnes <= 0:
                errors["load_capacity_tonnes"] = (
                    "Load capacity must be greater than zero."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.vehicle_number


class BusinessOwnedVehicle(Vehicle):
    """Admin-only proxy used to provide a dedicated business vehicle review panel."""

    class Meta:
        proxy = True
        verbose_name = "Business Vehicle"
        verbose_name_plural = "Business Vehicles"


class VehicleDocument(models.Model):
    """Versioned, private documents belonging to one specific vehicle."""

    class DocumentType(models.TextChoices):
        RC = "RC", "Registration Certificate"
        INSURANCE = "INSURANCE", "Insurance"
        PERMIT = "PERMIT", "Permit"
        OWNERSHIP_AUTHORIZATION = "OWNERSHIP_AUTHORIZATION", "Ownership Authorization"

    class VerificationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="documents")
    previous_version = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True,
        related_name="newer_versions",
    )
    document_type = models.CharField(max_length=30, choices=DocumentType.choices)
    document_file = models.FileField(upload_to="vehicle_documents/")
    # Insurance metadata belongs to the uploaded document version, not vehicle registration.
    insurance_provider = models.CharField(max_length=150, blank=True)
    insurance_policy_number = models.CharField(max_length=100, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    verification_status = models.CharField(
        max_length=10, choices=VerificationStatus.choices, default=VerificationStatus.PENDING,
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="verified_vehicle_documents",
    )
    rejection_reason = models.TextField(blank=True)

    def clean(self):
        super().clean()
        errors = {}
        if self.verification_status == self.VerificationStatus.VERIFIED:
            if not self.verified_at:
                errors["verified_at"] = "Verification date and time are required."
            if not self.verified_by_id or not self.verified_by.is_staff:
                errors["verified_by"] = "Only a staff reviewer can verify vehicle documents."
            if self.rejection_reason:
                errors["rejection_reason"] = "Verified documents cannot have a rejection reason."
        elif self.verification_status == self.VerificationStatus.REJECTED:
            if not self.rejection_reason.strip():
                errors["rejection_reason"] = "A rejection reason is required."
        elif self.verification_status == self.VerificationStatus.PENDING:
            if self.verified_at or self.verified_by_id or self.rejection_reason:
                errors["verification_status"] = "Pending documents cannot contain review details."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.vehicle.vehicle_number} - {self.get_document_type_display()}"


class VehicleAssignment(models.Model):
    """Business-specific approval to use one vehicle with one driver."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACTIVE = "ACTIVE", "Active"
        REJECTED = "REJECTED", "Rejected"
        ENDED = "ENDED", "Ended"
    active_guard = models.CharField(
        max_length=6,
        null=True,
        blank=True,
        editable=False,
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.PROTECT, related_name="assignments"
    )
    driver_business = models.ForeignKey(
        "drivers.DriverBusiness", on_delete=models.PROTECT,
        related_name="vehicle_assignments",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="requested_vehicle_assignments",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="approved_vehicle_assignments",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    status_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["driver_business", "active_guard"],
                name="one_active_vehicle_per_driver_business",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        association = self.driver_business
        vehicle = self.vehicle

        if association and vehicle:
            if vehicle.business_id and vehicle.business_id != association.business_id:
                errors["vehicle"] = "Business-owned vehicle must belong to the associated business."
            if vehicle.owner_driver_id and vehicle.owner_driver_id != association.driver_id:
                errors["vehicle"] = "Driver-owned vehicle must belong to the associated driver."

        if self.status == self.Status.ACTIVE:
            if not self.approved_by_id or not self.approved_at:
                errors["approved_at"] = "Active assignments require business-owner approval details."
            if self.approved_by_id and association and association.business.owner_id != self.approved_by_id:
                errors["approved_by"] = "Only the associated business owner can approve this assignment."
            if association and association.status != association.AssociationStatus.ACTIVE:
                errors["driver_business"] = "Driver must have an active business association."
            if vehicle and vehicle.verification_status != Vehicle.VerificationStatus.VERIFIED:
                errors["vehicle"] = "Only independently verified vehicles can be assigned."
            if vehicle and not vehicle.is_active:
                errors["vehicle"] = "Inactive vehicles cannot be assigned."
        elif self.status in [self.Status.PENDING, self.Status.REJECTED, self.Status.ENDED]:
            if self.status == self.Status.PENDING and (self.approved_by_id or self.approved_at):
                errors["status"] = "Pending assignments cannot contain approval details."
            if self.status == self.Status.REJECTED and not self.status_reason.strip():
                errors["status_reason"] = "A rejection reason is required."
            if self.status == self.Status.ENDED and not self.ended_at:
                errors["ended_at"] = "Ended assignments require an end timestamp."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        # MySQL-compatible protection: only ACTIVE assignments get a guard.
        self.active_guard = (
            "ACTIVE" if self.status == self.Status.ACTIVE else None
        )

        # Keep the guard synchronized when save(update_fields=...) is used.
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = set(update_fields) | {"active_guard"}

        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.vehicle.vehicle_number} - {self.driver_business} ({self.status})"
