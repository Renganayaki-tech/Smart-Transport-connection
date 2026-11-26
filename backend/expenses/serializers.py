from django.utils import timezone

from rest_framework import serializers

from businesses.models import Business
from trips.models import Trip

from .models import Expense, ExpenseReimbursement

from decimal import Decimal

MAX_RECEIPT_SIZE = 5 * 1024 * 1024

ALLOWED_RECEIPT_SIGNATURES = {
    "pdf": b"%PDF-",
    "jpg": b"\xff\xd8\xff",
    "jpeg": b"\xff\xd8\xff",
    "png": b"\x89PNG\r\n\x1a\n",
}
def validate_receipt_file(value):

    if value is None:
        return value

    if value.size > MAX_RECEIPT_SIZE:
        raise serializers.ValidationError(
            "Receipt file must not exceed 5 MB."
        )

    filename = value.name.lower()

    if "." not in filename:
        raise serializers.ValidationError(
            "Receipt must have a valid file extension."
        )

    extension = filename.rsplit(".", 1)[1]

    if extension not in ALLOWED_RECEIPT_SIGNATURES:
        raise serializers.ValidationError(
            "Only PDF, JPG, JPEG and PNG files are allowed."
        )

    expected_signature = ALLOWED_RECEIPT_SIGNATURES[extension]

    file_signature = value.read(len(expected_signature))

    value.seek(0)

    if not file_signature.startswith(expected_signature):
        raise serializers.ValidationError(
            "The uploaded file content does not match its extension."
        )

    return value


class ExpenseSerializer(serializers.ModelSerializer):
    
    receipt_available = serializers.SerializerMethodField()

    def get_receipt_available(self, obj):
        return bool(obj.receipt)

    category_display = serializers.CharField(
        source="get_category_display",
        read_only=True,
    )

    payment_method_display = serializers.CharField(
        source="get_payment_method_display",
        read_only=True,
    )

    paid_by_display = serializers.CharField(
        source="get_paid_by_display",
        read_only=True,
    )

    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta:
        model = Expense

        fields = [
            "id",
            "business",
            "trip",
            "category",
            "category_display",
            "amount",
            "expense_date",
            "description",
            "payment_method",
            "payment_method_display",
            "paid_by",
            "paid_by_display",
            "submitted_by",
            "status",
            "status_display",
            "receipt_available",
            "reviewed_by",
            "reviewed_at",
            "rejection_reason",
            "withdrawn_by",
            "withdrawn_at",
            "withdrawal_reason",
            "cancelled_by",
            "cancelled_at",
            "cancellation_reason",
            "created_at",
            "updated_at",
        ]

        read_only_fields = fields


class OwnerExpenseCreateSerializer(serializers.ModelSerializer):

    business = serializers.PrimaryKeyRelatedField(
        queryset=Business.objects.none(),
    )

    trip = serializers.PrimaryKeyRelatedField(
        queryset=Trip.objects.none(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Expense

        fields = [
            "business",
            "trip",
            "category",
            "amount",
            "expense_date",
            "description",
            "payment_method",
            "paid_by",
            "receipt",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        request = self.context.get("request")

        if request and request.user.is_authenticated:

            self.fields["business"].queryset = (
                Business.objects.filter(
                    owner=request.user,
                    is_active=True,
                )
            )

            self.fields["trip"].queryset = (
                Trip.objects.filter(
                    business__owner=request.user,
                    business__is_active=True,
                )
            )

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "Expense amount must be greater than zero."
            )

        return value

    def validate_expense_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError(
                "Expense date cannot be in the future."
            )

        return value

    def validate_receipt(self, value):
        return validate_receipt_file(value)
    
    def validate(self, attrs):
        business = attrs["business"]
        trip = attrs.get("trip")

        if trip and trip.business_id != business.id:
            raise serializers.ValidationError({
                "trip": (
                    "The selected trip must belong "
                    "to the selected business."
                )
            })

        return attrs
class DriverExpenseCreateSerializer(serializers.ModelSerializer):

    trip = serializers.PrimaryKeyRelatedField(
        queryset=Trip.objects.all(),
    )

    receipt = serializers.FileField(
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Expense

        fields = [
            "trip",
            "category",
            "amount",
            "expense_date",
            "description",
            "payment_method",
            "receipt",
        ]

    def validate_amount(self, value):

        if value <= 0:
            raise serializers.ValidationError(
                "Expense amount must be greater than zero."
            )

        return value

    def validate_expense_date(self, value):

        if value > timezone.localdate():
            raise serializers.ValidationError(
                "Expense date cannot be in the future."
            )

        return value

    def validate_receipt(self, value):
        return validate_receipt_file(value)
class ExpenseListQuerySerializer(serializers.Serializer):

    business = serializers.UUIDField(
        required=False,
    )

    status = serializers.ChoiceField(
        choices=Expense.Status.choices,
        required=False,
    )

    start_date = serializers.DateField(
        required=False,
    )

    end_date = serializers.DateField(
        required=False,
    )

    def validate(self, attrs):

        start_date = attrs.get("start_date")
        end_date = attrs.get("end_date")

        if (
            start_date
            and end_date
            and start_date > end_date
        ):
            raise serializers.ValidationError({
                "end_date": (
                    "End date cannot be earlier than start date."
                )
            })

        return attrs

class ExpenseRejectSerializer(serializers.Serializer):

    rejection_reason = serializers.CharField(
        required=True,
        allow_blank=False,
        trim_whitespace=True,
    )
    
class ExpenseWithdrawSerializer(serializers.Serializer):
    reason = serializers.CharField(
        required=True,
        allow_blank=False,
        trim_whitespace=True,
    )

class ExpenseCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(
        required=True,
        allow_blank=False,
        trim_whitespace=True,
    )
    
class ExpenseReimbursementCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    payment_date = serializers.DateField()

    payment_method = serializers.ChoiceField(
        choices=Expense.PaymentMethod.choices,
    )

    reference_note = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    
class ExpenseReimbursementSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseReimbursement
        fields = [
            "id",
            "expense",
            "amount",
            "payment_date",
            "payment_method",
            "paid_by",
            "reference_note",
            "created_at",
        ]
        read_only_fields = fields