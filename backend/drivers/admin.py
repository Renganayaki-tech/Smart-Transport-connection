import os
import mimetypes
from django.db import models

from django import forms
from django.contrib import admin
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html

from .models import DriverDocument, DriverProfile


@admin.register(DriverProfile)
class DriverProfileAdmin(admin.ModelAdmin):
 
    list_display = (
        "id",
        "full_name",
        "user",
        "additional_contact_number",
        "is_active",
        "created_at",
    )

    search_fields = (
        "full_name",
        "user__phone_number",
        "user__email",
    )

    list_filter = (
        "is_active",
        "created_at",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )

    ordering = ("-created_at",)

class DriverDocumentAdminForm(forms.ModelForm):

    class Meta:
        model = DriverDocument
        fields = "__all__"
        widgets = {
            "document_file": forms.FileInput(),
        }
@admin.register(DriverDocument)
class DriverDocumentAdmin(admin.ModelAdmin):
    form = DriverDocumentAdminForm

    list_display = (
        "id",
        "driver",
        "document_type",
        "verification_status",
        "uploaded_at",
        "verified_at",
        "verified_by",
    )

    search_fields = (
        "driver__full_name",
        "driver__user__phone_number",
        "driver__user__email",
    )

    list_filter = (
        "document_type",
        "verification_status",
        "uploaded_at",
    )

    readonly_fields = (
        "id",
        "uploaded_at",
        "view_document_link",
    )

    ordering = ("-uploaded_at",)

    fields = (
        "driver",
        "previous_version",
        "document_type",
        "document_file",
        "view_document_link",
        "verification_status",
        "expiry_date",
        "licence_classes",
        "verified_at",
        "verified_by",
        "rejection_reason",
        "id",
        "uploaded_at",
    )
    
    def get_urls(self):
        urls = super().get_urls()

        custom_urls = [
            path(
                "<uuid:object_id>/view-document/",
                self.admin_site.admin_view(self.view_document),
                name="drivers_driverdocument_view_document",
            ),
        ]

        return custom_urls + urls

    @admin.display(description="View uploaded document")
    def view_document_link(self, obj):
        if not obj or not obj.document_file:
            return "No document uploaded"

        url = reverse(
            "admin:drivers_driverdocument_view_document",
            args=[obj.pk],
        )

        return format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer">'
            'View document</a>',
            url,
        )

    def view_document(self, request, object_id):
        if not self.has_view_or_change_permission(request):
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied

        document = get_object_or_404(
            DriverDocument,
            pk=object_id,
        )

        if not document.document_file:
            raise Http404("Document file not found.")

        try:
            file_handle = document.document_file.open("rb")
        except (FileNotFoundError, OSError, ValueError):
            raise Http404("Document file is unavailable.")

        filename = os.path.basename(document.document_file.name)

        content_type, _ = mimetypes.guess_type(filename)

        allowed_types = {
            "application/pdf",
            "image/jpeg",
            "image/png",
        }

        if content_type not in allowed_types:
            file_handle.close()
            raise Http404("Unsupported document format.")

        response = FileResponse(
            file_handle,
            content_type=content_type,
        )

        response["Content-Disposition"] = (
            f'inline; filename="{filename}"'
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"

        return response
