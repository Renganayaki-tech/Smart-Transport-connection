from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .forms import (
    ManiLoadUserChangeForm,
    ManiLoadUserCreationForm,
)
from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = ManiLoadUserCreationForm
    form = ManiLoadUserChangeForm

    model = User

    ordering = ("phone_number",)

    list_display = (
        "id",
        "phone_number",
        "email",
        "is_active",
        "is_staff",
        "phone_verified_at",
        "email_verified_at",
    )

    list_filter = (
        "is_active",
        "is_staff",
        "is_superuser",
    )

    search_fields = (
        "phone_number",
        "email",
        "first_name",
        "last_name",
    )

    fieldsets = (
        ("Personal Information", {
            "fields": (
                "phone_number",
                "email",
                "first_name",
                "last_name",
            )
        }),
        ("Verification", {
            "fields": (
                "phone_verified_at",
                "email_verified_at",
            )
        }),
        ("Permissions", {
            "fields": (
                "is_active",
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            )
        }),
        ("Important Dates", {
            "fields": (
                "last_login",
                "date_joined",
            )
        }),
    )

    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": (
                "phone_number",
                "email",
                "first_name",
                "last_name",
                "password1",
                "password2",
            ),
        }),
    )

    readonly_fields = (
        "last_login",
        "date_joined",
        "phone_verified_at",
        "email_verified_at",
    )

    filter_horizontal = (
        "groups",
        "user_permissions",
    )
