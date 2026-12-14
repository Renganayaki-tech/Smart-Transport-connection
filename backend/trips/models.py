import uuid

from django.conf import settings
from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, F


class Trip(models.Model):

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ASSIGNED = "ASSIGNED", "Assigned"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    class QuantityUnit(models.TextChoices):
        TONNES = "TONNES", "Tonnes"
        KG = "KG", "Kilograms"
        BAGS = "BAGS", "Bags"
        PIECES = "PIECES", "Pieces"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="trips"
    )

    vehicle = models.ForeignKey(
        "vehicles.Vehicle",
        on_delete=models.PROTECT,
        related_name="trips",
        null=True,
        blank=True
    )

    vehicle_assignment = models.ForeignKey(
        "vehicles.VehicleAssignment",
        on_delete=models.PROTECT,
        related_name="trips",
        null=True,
        blank=True,
    )

    driver = models.ForeignKey(
        "drivers.DriverProfile",
        on_delete=models.PROTECT,
        related_name="trips",
        null=True,
        blank=True
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_trips"
    )

    customer_name = models.CharField(max_length=150)
    customer_phone = models.CharField(max_length=16, blank=True)

    pickup_location = models.CharField(max_length=255)
    drop_location = models.CharField(max_length=255)

    goods_description = models.CharField(max_length=255)

    load_quantity = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    quantity_unit = models.CharField(
        max_length=10,
        choices=QuantityUnit.choices
    )

    # Required at assignment time for BAGS/PIECES/OTHER so capacity can be checked.
    load_weight_tonnes = models.DecimalField(
        max_digits=10, decimal_places=3, null=True, blank=True
    )

    agreed_rent = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    planned_start_datetime = models.DateTimeField()
    planned_end_datetime = models.DateTimeField()

    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.DRAFT
    )
    cancelled_at = models.DateTimeField(
        null=True,
        blank=True
    )
    completed_at = models.DateTimeField(
    null=True,
    blank=True,
    )   

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(load_quantity__gt=0),
                name="trip_quantity_must_be_positive"
            ),
            models.CheckConstraint(
                condition=Q(agreed_rent__gte=0),
                name="trip_rent_cannot_be_negative"
            ),
            models.CheckConstraint(
                condition=Q(
                    planned_end_datetime__gt=F(
                        "planned_start_datetime"
                    )
                ),
                name="trip_end_must_be_after_start"
            ),
        ]

    def clean(self):
        errors = {}

        Business = apps.get_model("businesses", "Business")
        Vehicle = apps.get_model("vehicles", "Vehicle")
        DriverProfile = apps.get_model("drivers", "DriverProfile")
        DriverBusiness = apps.get_model("drivers", "DriverBusiness")
        VehicleAssignment = apps.get_model("vehicles", "VehicleAssignment")

        # Check the planned trip duration.
        if self.planned_start_datetime and self.planned_end_datetime:
            if self.planned_end_datetime <= self.planned_start_datetime:
                errors["planned_end_datetime"] = (
                    "Planned end must be after planned start."
                )

        # Assigned and in-progress trips require both a vehicle and driver.
        requires_assignment = self.status in [
            self.Status.ASSIGNED,
            self.Status.IN_PROGRESS,
        ]

        if requires_assignment:
            if not self.vehicle_id:
                errors["vehicle"] = (
                    "A vehicle is required for an assigned trip."
                )

            if not self.driver_id:
                errors["driver"] = (
                    "A driver is required for an assigned trip."
                )

        # Check whether the selected business is active.
        if self.business_id:
            business = Business.objects.filter(
                pk=self.business_id
            ).first()

            if business and not business.is_active:
                if self._state.adding or requires_assignment:
                    errors["business"] = (
                        "An inactive business cannot create or assign trips."
                    )

        # A trip may use a business-owned vehicle or a driver-owned vehicle,
        # but only through the active assignment for this exact driver/business.
        if self.business_id and self.vehicle_id:
            vehicle = Vehicle.objects.filter(pk=self.vehicle_id).first()

            if vehicle:
                owner_matches = (
                    vehicle.business_id == self.business_id
                    or (
                        self.driver_id
                        and vehicle.owner_driver_id == self.driver_id
                    )
                )
                if not owner_matches:
                    errors["vehicle"] = (
                        "The selected vehicle must belong to this business "
                        "or to the assigned driver."
                    )
                elif requires_assignment and not vehicle.is_active:
                    errors["vehicle"] = (
                        "An inactive vehicle cannot be assigned to a trip."
                    )

                # Driver-owned personal vehicles do not require a separate
                # business VehicleAssignment approval. Their owner identity,
                # active business association, verification, documents,
                # licence, capacity and scheduling checks are validated in
                # the assignment/status services.
                #
                # Business-owned vehicle approval rules remain unchanged here.

        # Check driver eligibility when the trip is assigned or in progress.
        if self.business_id and self.driver_id and requires_assignment:

            driver = DriverProfile.objects.filter(
                pk=self.driver_id
            ).first()

            if not driver:
                errors["driver"] = "The selected driver does not exist."

            elif not driver.is_active:
                errors["driver"] = (
                    "An inactive driver cannot be assigned to a trip."
                )

            elif not driver.is_registration_ready:
                errors["driver"] = (
                    "The driver must complete document verification "
                    "before being assigned."
                )

            else:
                # This block runs only when the driver is active
                # and registration-ready.
                association_exists = DriverBusiness.objects.filter(
                    business_id=self.business_id,
                    driver_id=self.driver_id,
                    status=DriverBusiness.AssociationStatus.ACTIVE
                ).exists()

                if not association_exists:
                    errors["driver"] = (
                        "The driver must have an active association "
                        "with this business."
                    )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.customer_name} - "
            f"{self.pickup_location} to {self.drop_location}"
        )
