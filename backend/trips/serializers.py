from rest_framework import serializers

from expenses.services import get_total_approved_trip_expenses

from .models import Trip

from financials.serializers import CommissionInputSerializer

from decimal import Decimal

class TripSerializer(serializers.ModelSerializer):
    
    total_trip_expense = serializers.SerializerMethodField()
    business_name = serializers.CharField(source='business.business_name', read_only=True)
    assigned_driver_name = serializers.CharField(
        source='driver.full_name', read_only=True, allow_null=True
    )
    assigned_vehicle_number = serializers.CharField(
        source='vehicle.vehicle_number', read_only=True, allow_null=True
    )

    class Meta:
        model = Trip

        fields = [
            "id",
            "business",
            "business_name",
            "assigned_driver_name",
            "assigned_vehicle_number",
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
            "load_weight_tonnes",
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
            "business_name",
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

        quantity_unit = attrs.get("quantity_unit", getattr(self.instance, "quantity_unit", None))
        weight = attrs.get("load_weight_tonnes", getattr(self.instance, "load_weight_tonnes", None))
        if quantity_unit in [Trip.QuantityUnit.BAGS, Trip.QuantityUnit.PIECES, Trip.QuantityUnit.OTHER] and weight is not None and weight <= 0:
            errors["load_weight_tonnes"] = "Total load weight must be greater than zero tonnes."
        if quantity_unit in [Trip.QuantityUnit.TONNES, Trip.QuantityUnit.KG] and weight is not None:
            errors["load_weight_tonnes"] = "Enter load weight separately only for BAGS, PIECES or OTHER."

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