from django.contrib import admin

from .models import Business


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):

    list_display = (
        "business_name",
        "owner",
        "phone_number",
        "city",
        "state",
        "created_at",
    )

    search_fields = (
        "business_name",
        "phone_number",
        "email",
        "owner__phone_number",
    )

    list_filter = (
        "state",
        "city",
        "created_at",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )

    ordering = ("-created_at",)
