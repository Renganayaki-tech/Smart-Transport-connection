from django.contrib import admin
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Vehicle, VehicleDocument, BusinessOwnedVehicle


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = (
        "vehicle_number",
        "business",
        "owner_driver",
        "verification_status",
        "required_licence_class",
        "vehicle_type",
        "is_active",
        "created_at",
    )
    search_fields = (
        "vehicle_number",
        "business__business_name",
        "owner_driver__full_name",
    )
    list_filter = (
        "vehicle_type",
        "permit_type",
        "verification_status",
        "is_active",
        "created_at",
    )
    readonly_fields = (
        "id",
        "reviewed_at",
        "reviewed_by",
        "created_at",
        "updated_at",
    )
    ordering = ("-created_at",)
    fieldsets = (
        ("Vehicle", {"fields": (
            "id", "business", "owner_driver", "vehicle_number", "vehicle_type",
            "other_vehicle_type", "load_capacity_tonnes", "permit_type",
            "other_permit_type", "is_active",
        )}),
        ("Main Admin verification", {"fields": (
            "verification_status", "required_licence_class", "verification_reason",
            "reviewed_by", "reviewed_at",
        )}),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )

    def save_model(self, request, obj, form, change):
        if not request.user.is_staff:
            raise ValidationError("Only Main Admin staff can review vehicles.")

        if obj.verification_status == Vehicle.VerificationStatus.PENDING:
            obj.reviewed_by = None
            obj.reviewed_at = None
            obj.verification_reason = ""
        else:
            obj.reviewed_by = request.user
            obj.reviewed_at = timezone.now()
            if obj.verification_status == Vehicle.VerificationStatus.VERIFIED:
                obj.verification_reason = ""
        super().save_model(request, obj, form, change)


@admin.register(VehicleDocument)
class VehicleDocumentAdmin(admin.ModelAdmin):
    list_display = (
        "vehicle", "document_type", "verification_status", "insurance_provider",
        "insurance_policy_number", "expiry_date",
        "uploaded_at", "verified_by", "verified_at",
    )
    list_filter = ("document_type", "verification_status", "uploaded_at", "vehicle__business")
    search_fields = (
        "vehicle__vehicle_number", "vehicle__business__business_name",
        "insurance_provider", "insurance_policy_number",
    )
    readonly_fields = (
        "id", "vehicle", "document_file", "previous_version", "uploaded_at",
        "verified_by", "verified_at",
    )

    def save_model(self, request, obj, form, change):
        if not request.user.is_staff:
            raise ValidationError("Only Main Admin staff can review vehicle documents.")

        latest = VehicleDocument.objects.filter(
            vehicle=obj.vehicle,
            document_type=obj.document_type,
        ).order_by("-uploaded_at", "-pk").first()
        if latest and obj.pk and latest.pk != obj.pk:
            raise ValidationError("This document version is superseded. Only the latest upload can be reviewed.")

        if obj.verification_status == VehicleDocument.VerificationStatus.PENDING:
            obj.verified_by = None
            obj.verified_at = None
            obj.rejection_reason = ""
        else:
            obj.verified_by = request.user
            obj.verified_at = timezone.now()
            if obj.verification_status == VehicleDocument.VerificationStatus.VERIFIED:
                obj.rejection_reason = ""
        super().save_model(request, obj, form, change)
        from .services import synchronize_vehicle_document_status
        synchronize_vehicle_document_status(obj.vehicle, reviewed_document=obj)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BusinessOwnedVehicle)
class BusinessOwnedVehicleAdmin(VehicleAdmin):
    """Separate Main Admin queue for business-owned vehicle verification."""
    list_display = (
        "vehicle_number", "business", "verification_status",
        "vehicle_type", "is_active", "created_at",
    )
    search_fields = ("vehicle_number", "business__business_name")
    list_filter = ("verification_status", "vehicle_type", "is_active", "created_at")

    def get_queryset(self, request):
        return super().get_queryset(request).filter(business__isnull=False, owner_driver__isnull=True)
