import re
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction

from rest_framework import serializers

from businesses.models import Business
from .models import Vehicle


class VehicleSerializer(serializers.ModelSerializer):

    business = serializers.PrimaryKeyRelatedField(
        queryset=Business.objects.filter(is_active=True)
    )

    vehicle_number = serializers.CharField(
        max_length=20,
        validators=[],
    )

    load_capacity_tonnes = serializers.DecimalField(
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    class Meta:
        model = Vehicle

        fields = [
            "id",
            "business",
            "vehicle_number",
            "vehicle_type",
            "other_vehicle_type",
            "load_capacity_tonnes",
            "permit_type",
            "other_permit_type",
            "insurance_provider",
            "insurance_policy_number",
            "insurance_expiry_date",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

    def validate_business(self, business):

        request = self.context.get("request")

        if request is None or business.owner_id != request.user.id:
            raise serializers.ValidationError(
                "You do not have permission to use this business."
            )

        return business

    def validate_vehicle_number(self, value):

        normalized_number = re.sub(
            r"[\s-]+",
            "",
            value,
        ).upper()

        if not re.fullmatch(r"[A-Z0-9]+", normalized_number):
            raise serializers.ValidationError(
                "Vehicle number can contain only letters and numbers, "
                "with optional spaces or hyphens."
            )

        if len(normalized_number) > 20:
            raise serializers.ValidationError(
                "Vehicle number cannot exceed 20 characters "
                "after normalization."
            )

        existing_vehicles = Vehicle.objects.filter(
            vehicle_number=normalized_number
        )

        if self.instance:
            existing_vehicles = existing_vehicles.exclude(
                pk=self.instance.pk
            )

        if existing_vehicles.exists():
            raise serializers.ValidationError(
                "This vehicle registration number is already registered."
            )

        return normalized_number

    def validate(self, attrs):

        vehicle_type = attrs.get(
            "vehicle_type",
            getattr(self.instance, "vehicle_type", None),
        )

        other_vehicle_type = attrs.get(
            "other_vehicle_type",
            getattr(self.instance, "other_vehicle_type", ""),
        )

        permit_type = attrs.get(
            "permit_type",
            getattr(self.instance, "permit_type", None),
        )

        other_permit_type = attrs.get(
            "other_permit_type",
            getattr(self.instance, "other_permit_type", ""),
        )

        insurance_provider = attrs.get(
            "insurance_provider",
            getattr(self.instance, "insurance_provider", ""),
        )

        insurance_policy_number = attrs.get(
            "insurance_policy_number",
            getattr(self.instance, "insurance_policy_number", ""),
        )

        insurance_expiry_date = attrs.get(
            "insurance_expiry_date",
            getattr(self.instance, "insurance_expiry_date", None),
        )

        if vehicle_type == Vehicle.VehicleType.OTHER:
            if not other_vehicle_type.strip():
                raise serializers.ValidationError({
                    "other_vehicle_type": (
                        "Please describe the other vehicle type."
                    )
                })
        elif other_vehicle_type.strip():
            raise serializers.ValidationError({
                "other_vehicle_type": (
                    "This field is only allowed when vehicle type is OTHER."
                )
            })

        if permit_type == Vehicle.PermitType.OTHER:
            if not other_permit_type.strip():
                raise serializers.ValidationError({
                    "other_permit_type": (
                        "Please describe the other permit type."
                    )
                })
        elif other_permit_type.strip():
            raise serializers.ValidationError({
                "other_permit_type": (
                    "This field is only allowed when permit type is OTHER."
                )
            })

        insurance_values = [
            bool(insurance_provider.strip()),
            bool(insurance_policy_number.strip()),
            insurance_expiry_date is not None,
        ]

        if any(insurance_values) and not all(insurance_values):
            raise serializers.ValidationError({
                "insurance_provider": (
                    "Provide insurance provider, policy number, "
                    "and expiry date together."
                )
            })

        return attrs

    def handle_model_validation_error(self, exc):

        if hasattr(exc, "message_dict"):
            errors = exc.message_dict
        else:
            errors = {
                "non_field_errors": exc.messages
            }

        raise serializers.ValidationError(errors)

    def handle_database_integrity_error(self, exc):

        error_message = str(exc).lower()

        if "vehicle_number" in error_message:
            raise serializers.ValidationError({
                "vehicle_number": (
                    "This vehicle registration number is already registered."
                )
            })

        raise serializers.ValidationError({
            "non_field_errors": (
                "The vehicle could not be saved because it conflicts "
                "with existing data."
            )
        })

    def create(self, validated_data):

        try:
            with transaction.atomic():
                return super().create(validated_data)

        except DjangoValidationError as exc:
            self.handle_model_validation_error(exc)

        except IntegrityError as exc:
            self.handle_database_integrity_error(exc)

    def update(self, instance, validated_data):

        try:
            with transaction.atomic():
                return super().update(instance, validated_data)

        except DjangoValidationError as exc:
            self.handle_model_validation_error(exc)

        except IntegrityError as exc:
            self.handle_database_integrity_error(exc)
