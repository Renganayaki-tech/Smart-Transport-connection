from django.contrib import admin

from .models import Vehicle


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):

    list_display = (
        "vehicle_number",
        "business",
        "vehicle_type",
        "load_capacity_tonnes",
        "permit_type",
        "insurance_expiry_date",
        
        "is_active",
        "created_at",
    )

    search_fields = (
        "vehicle_number",
        "business__business_name",
        "insurance_policy_number",
    )

    list_filter = (
        "vehicle_type",
        "permit_type",
        "is_active",
        "created_at",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )

    ordering = ("-created_at",)
