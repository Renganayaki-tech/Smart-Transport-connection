import re
import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from businesses.models import Business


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

    business = models.ForeignKey(
        Business,
        on_delete=models.PROTECT,
        related_name="vehicles",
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
