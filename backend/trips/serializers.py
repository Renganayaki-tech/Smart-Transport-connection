from rest_framework import serializers

from expenses.services import get_total_approved_trip_expenses

from .models import Trip

from financials.serializers import CommissionInputSerializer

from decimal import Decimal

class TripSerializer(serializers.ModelSerializer):
    
    total_trip_expense = serializers.SerializerMethodField()

    class Meta:
        model = Trip

        fields = [
            "id",
            "business",
            "vehicle",
            "driver",
            "created_by",
            "customer_name",
            "customer_phone",
            "pickup_location",
            "drop_location",
            "goods_description",
            "load_quantity",
            "quantity_unit",
            "agreed_rent",
            "planned_start_datetime",
            "planned_end_datetime",
            "status",
            "notes",
            "created_at",
            "updated_at",
            "total_trip_expense",
        ]

        read_only_fields = [
            "id",
            "vehicle",
            "driver",
            "created_by",
            "status",
            "created_at",
            "updated_at",
            "total_trip_expense",
        ]
    def get_total_trip_expense(self, obj):
        return get_total_approved_trip_expenses(trip=obj)

    def to_internal_value(self, data):

        errors = {}

        if "vehicle" in data:
            errors["vehicle"] = (
                "Vehicle assignment must use the trip assignment endpoint."
            )

        if "driver" in data:
            errors["driver"] = (
                "Driver assignment must use the trip assignment endpoint."
            )

        if errors:
            raise serializers.ValidationError(errors)

        return super().to_internal_value(data)

    def validate_load_quantity(self, value):

        if value <= 0:
            raise serializers.ValidationError(
                "Load quantity must be greater than zero."
            )

        return value

    def validate_agreed_rent(self, value):

        if value < 0:
            raise serializers.ValidationError(
                "Agreed rent cannot be negative."
            )

        return value

    def validate(self, attrs):

        request = self.context.get("request")

        if not request:
            raise serializers.ValidationError(
                "Request context is required."
            )

        business = attrs.get(
            "business",
            getattr(self.instance, "business", None)
        )

        start_datetime = attrs.get(
            "planned_start_datetime",
            getattr(self.instance, "planned_start_datetime", None)
        )

        end_datetime = attrs.get(
            "planned_end_datetime",
            getattr(self.instance, "planned_end_datetime", None)
        )

        errors = {}

        if business:

            if business.owner_id != request.user.id:
                errors["business"] = (
                    "You can only manage trips for your own business."
                )

            if not business.is_active:
                errors["business"] = (
                    "Trips cannot be created or updated "
                    "for an inactive business."
                )

        if (
            start_datetime
            and end_datetime
            and end_datetime <= start_datetime
        ):
            errors["planned_end_datetime"] = (
                "Planned end must be after planned start."
            )

        if errors:
            raise serializers.ValidationError(errors)

        return attrs

class DriverPaymentInputSerializer(serializers.Serializer):

    agreed_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

class TripAssignmentSerializer(serializers.Serializer):

    vehicle = serializers.UUIDField()

    driver = serializers.UUIDField()

    commissions = CommissionInputSerializer(
        many=True,
        required=False,
        allow_empty=True,
        max_length=2,
    )

    driver_payment_data = DriverPaymentInputSerializer(
        required=False
    )

    def validate_commissions(self, value):
        commission_types = [
            item["commission_type"]
            for item in value
        ]

        if len(commission_types) != len(set(commission_types)):
            raise serializers.ValidationError(
                "Only one commission of each type is allowed per trip."
            )

        return value
class TripStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=Trip.Status.choices
    )