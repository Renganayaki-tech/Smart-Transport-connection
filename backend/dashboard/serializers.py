from django.utils import timezone
from rest_framework import serializers
from trips.models import Trip

class DashboardFilterSerializer(serializers.Serializer):

    year = serializers.IntegerField(
        required=False,
        min_value=2000,
        max_value=2100,
    )

    month = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=12,
    )

    def validate(self, attrs):
        current_date = timezone.localdate()

        attrs.setdefault("year", current_date.year)
        attrs.setdefault("month", current_date.month)

        return attrs

class RecentTripSerializer(serializers.ModelSerializer):

    class Meta:
        model = Trip

        fields = [
            "id",
            "customer_name",
            "pickup_location",
            "drop_location",
            "agreed_rent",
            "status",
            "planned_start_datetime",
        ]

class TripIncomeSerializer(serializers.Serializer):

    trip_id = serializers.UUIDField()
    customer_name = serializers.CharField()
    trip_date = serializers.DateTimeField()
    status = serializers.CharField()

    agreed_rent = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    adjusted_rent = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    collections = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    outstanding = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        allow_null=True,
    )

    driver_compensation = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    commission_cost = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    approved_expenses = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    recognized_revenue = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        allow_null=True,
    )

    net_profit = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        allow_null=True,
    )

class DriverTripCountsSerializer(serializers.Serializer):
    assigned = serializers.IntegerField()
    in_progress = serializers.IntegerField()
    completed = serializers.IntegerField()


class DriverPaymentSummarySerializer(serializers.Serializer):
    current_agreed = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )
    received_under_current_agreements = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )
    remaining_under_current_agreements = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )


class DriverExpenseSummarySerializer(serializers.Serializer):
    pending = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )
    approved = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )
    rejected = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )
    total_submitted = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
    )
    pending_count = serializers.IntegerField()
    approved_count = serializers.IntegerField()
    rejected_count = serializers.IntegerField()


class DriverDashboardSerializer(serializers.Serializer):
    trips = DriverTripCountsSerializer()
    payments = DriverPaymentSummarySerializer()
    expenses = DriverExpenseSummarySerializer()
    recent_trips = RecentTripSerializer(many=True)
