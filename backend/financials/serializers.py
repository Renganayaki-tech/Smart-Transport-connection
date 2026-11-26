from decimal import Decimal

from rest_framework import serializers

from drivers.models import DriverProfile
from .models import( 
    Payment, 
    Refund, 
    Commission,
    DriverPaymentTransaction,
    Settlement,
    FinancialAdjustment,
)

class CommissionInputSerializer(serializers.Serializer):

    commission_type = serializers.ChoiceField(
        choices=["BROKER", "PLATFORM"]
    )

    calculation_method = serializers.ChoiceField(
        choices=["PERCENTAGE", "FIXED"]
    )

    percentage_rate = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        required=False,
        allow_null=True,
    )

    fixed_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        allow_null=True,
    )

    payer_type = serializers.ChoiceField(
        choices=["BUSINESS", "DRIVER", "OTHER"],
        default="BUSINESS",
    )

    payer_driver = serializers.UUIDField(
        required=False,
        allow_null=True,
    )

    payer_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
    )

    recipient_type = serializers.ChoiceField(
    choices=["BROKER", "PLATFORM"]
    )
    

    recipient_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
    )

    recipient_contact = serializers.CharField(
        max_length=30,
        required=False,
        allow_blank=True,
    )

    def validate(self, attrs):

        method = attrs["calculation_method"]
        percentage = attrs.get("percentage_rate")
        fixed = attrs.get("fixed_amount")

        errors = {}

        if method == "PERCENTAGE":

            if percentage is None or fixed is not None:
                errors["percentage_rate"] = (
                    "Percentage commission requires percentage_rate "
                    "and must not include fixed_amount."
                )

            elif percentage <= Decimal("0") or percentage > Decimal("100"):
                errors["percentage_rate"] = (
                    "Percentage must be greater than 0 and at most 100."
                )

        elif method == "FIXED":

            if fixed is None or percentage is not None:
                errors["fixed_amount"] = (
                    "Fixed commission requires fixed_amount "
                    "and must not include percentage_rate."
                )

            elif fixed <= Decimal("0"):
                errors["fixed_amount"] = (
                    "Fixed commission must be greater than zero."
                )

        commission_type = attrs["commission_type"]
        recipient_type = attrs["recipient_type"]

        if commission_type == "BROKER":

            if recipient_type != "BROKER":
                errors["recipient_type"] = (
                    "Broker commission must have a broker recipient."
                )

            if not attrs.get("recipient_name", "").strip():
                errors["recipient_name"] = (
                    "Broker name is required."
                )

        elif commission_type == "PLATFORM":

            if recipient_type != "PLATFORM":
                errors["recipient_type"] = (
                    "Platform commission must have a platform recipient."
                )

        payer_type = attrs["payer_type"]

        if payer_type == "DRIVER" and not attrs.get("payer_driver"):
            errors["payer_driver"] = (
                "Select a driver when the payer is a driver."
            )

        if payer_type != "DRIVER" and attrs.get("payer_driver"):
            errors["payer_driver"] = (
                "A payer driver can only be supplied when payer_type is DRIVER."
            )
        
        if payer_type == "OTHER":
            if not (attrs.get("payer_name") or "").strip():
                errors["payer_name"] = (
                    "Payer name is required when payer type is OTHER."
            )


        if errors:
            raise serializers.ValidationError(errors)

        return attrs


class CustomerPaymentCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    payment_date = serializers.DateField(required=False)

    payment_method = serializers.ChoiceField(
        choices=Payment.PaymentMethod.choices
    )

    payer_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
    )

    payer_contact = serializers.CharField(
        max_length=30,
        required=False,
        allow_blank=True,
    )

    recipient_type = serializers.ChoiceField(
        choices=Payment.RecipientType.choices
    )

    recipient_driver = serializers.PrimaryKeyRelatedField(
        queryset=DriverProfile.objects.all(),
        required=False,
        allow_null=True,
    )

    recipient_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
    )

    received_on_behalf_of_business = serializers.BooleanField(
        required=False,
        default=False,
    )

    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
    )

    notes = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    def validate(self, attrs):
        recipient_type = attrs["recipient_type"]
        driver = attrs.get("recipient_driver")

        if recipient_type == Payment.RecipientType.DRIVER and not driver:
            raise serializers.ValidationError({
                "recipient_driver": "Select the driver who received the payment."
            })

        if recipient_type != Payment.RecipientType.DRIVER and driver:
            raise serializers.ValidationError({
                "recipient_driver": "A driver can only be selected for a driver recipient."
            })

        if recipient_type == Payment.RecipientType.OTHER:
            if not attrs.get("recipient_name", "").strip():
                raise serializers.ValidationError({
                    "recipient_name": "Recipient name is required."
                })

        if (
            attrs.get("received_on_behalf_of_business", False)
            and recipient_type != Payment.RecipientType.DRIVER
        ):
            raise serializers.ValidationError({
                "received_on_behalf_of_business":
                    "Only a driver can receive payment on behalf of the business."
            })

        return attrs


class CustomerPaymentReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "trip",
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
            "created_at",
        ]
        read_only_fields = fields


class CustomerRefundCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    refund_date = serializers.DateField(required=False)

    refund_method = serializers.ChoiceField(
        choices=Payment.PaymentMethod.choices
    )

    reason = serializers.CharField()

    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
    )

    def validate_reason(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "A refund reason is required."
            )
        return value


class CustomerRefundReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Refund
        fields = [
            "id",
            "payment",
            "amount",
            "refund_date",
            "refund_method",
            "reason",
            "reference",
            "created_at",
        ]
        read_only_fields = fields



class DriverPaymentTransactionCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    payment_date = serializers.DateField(required=False)
    payment_method = serializers.ChoiceField(
        choices=DriverPaymentTransaction._meta.get_field(
            "payment_method"
        ).choices
    )
    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
    )
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
    )


class DriverPaymentTransactionReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = DriverPaymentTransaction
        fields = [
            "id",
            "driver_payment",
            "amount",
            "payment_date",
            "payment_method",
            "reference",
            "notes",
            "recorded_by",
            "created_at",
        ]
        read_only_fields = fields


class SettlementCreateSerializer(serializers.Serializer):
    transaction_type = serializers.ChoiceField(
        choices=[
            ("CUSTOMER_PAYMENT", "Customer Payment"),
            ("DRIVER_PAYMENT", "Driver Payment"),
        ]
    )
    transaction_id = serializers.UUIDField()
    settled_on = serializers.DateField(required=False)
    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
    )
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
    )


class SettlementReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Settlement
        fields = [
            "id",
            "business",
            "trip",
            "payment",
            "driver_payment_transaction",
            "settled_on",
            "reference",
            "notes",
            "recorded_by",
            "created_at",
        ]
        read_only_fields = fields


class FinancialAdjustmentCreateSerializer(serializers.Serializer):
    amount_delta = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
    )
    reason = serializers.CharField()

    def validate_amount_delta(self, value):
        if value == Decimal("0.00"):
            raise serializers.ValidationError(
                "Adjustment amount must not be zero."
            )
        return value

    def validate_reason(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "An adjustment reason is required."
            )
        return value.strip()


class FinancialAdjustmentReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinancialAdjustment
        fields = [
            "id",
            "trip",
            "business",
            "commission",
            "adjustment_type",
            "amount_delta",
            "reason",
            "recorded_by",
            "created_at",
        ]
        read_only_fields = fields
