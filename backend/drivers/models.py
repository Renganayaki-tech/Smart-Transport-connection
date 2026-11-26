import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from accounts.managers import normalize_phone_number
from businesses.models import Business


class DriverProfile(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="driver_profile",
    )

    full_name = models.CharField(
        max_length=150,
    )

    additional_contact_number = models.CharField(
        max_length=16,
        blank=True,
    )

    is_active = models.BooleanField(
        default=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    @property
    def is_registration_ready(self):
        """
        A driver is eligible only when:
        1. A current Driving Licence exists and is verified.
        2. At least one current identity document exists.
        3. Every latest document version is verified.
        """

        document_types = [
            DriverDocument.DocumentType.DRIVING_LICENCE,
            DriverDocument.DocumentType.AADHAAR,
            DriverDocument.DocumentType.PAN,
        ]

        latest_documents = []

        for document_type in document_types:
            latest_document = (
                self.documents
                .filter(document_type=document_type)
                .order_by("-uploaded_at", "-pk")
                .first()
            )

            if latest_document:
                latest_documents.append(latest_document)

        if not latest_documents:
            return False

        # Any latest pending or rejected document blocks eligibility.
        if any(
            document.verification_status
            != DriverDocument.VerificationStatus.VERIFIED
            for document in latest_documents
        ):
            return False

        latest_by_type = {
            document.document_type: document
            for document in latest_documents
        }

        has_verified_licence = (
            DriverDocument.DocumentType.DRIVING_LICENCE
            in latest_by_type
        )

        has_verified_identity = any(
            document_type in latest_by_type
            for document_type in [
                DriverDocument.DocumentType.AADHAAR,
                DriverDocument.DocumentType.PAN,
            ]
        )

        return has_verified_licence and has_verified_identity

    def clean(self):
        super().clean()

        errors = {}

        self.full_name = (self.full_name or "").strip()

        if not self.full_name:
            errors["full_name"] = "Driver's full name is required."

        try:
            normalized_number = normalize_phone_number(
                self.additional_contact_number
            )

            self.additional_contact_number = (
                normalized_number or ""
            )

        except ValidationError as error:
            errors["additional_contact_number"] = error.messages

        if self.additional_contact_number and self.user_id:
            primary_number = normalize_phone_number(
                self.user.phone_number
            )

            if self.additional_contact_number == primary_number:
                errors["additional_contact_number"] = (
                    "Additional contact number must be different "
                    "from the account's primary phone number."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.full_name


class DriverDocument(models.Model):

    class DocumentType(models.TextChoices):
        DRIVING_LICENCE = "DRIVING_LICENCE", "Driving Licence"
        AADHAAR = "AADHAAR", "Aadhaar"
        PAN = "PAN", "PAN"

    class VerificationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    driver = models.ForeignKey(
        DriverProfile,
        on_delete=models.PROTECT,
        related_name="documents",
    )
    previous_version = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="newer_versions",
    )

    document_type = models.CharField(
        max_length=20,
        choices=DocumentType.choices,
    )

    document_file = models.FileField(
        upload_to="driver_documents/",
    )

    verification_status = models.CharField(
        max_length=10,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
    )

    uploaded_at = models.DateTimeField(
        auto_now_add=True,
    )

    verified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_driver_documents",
    )

    rejection_reason = models.TextField(
        blank=True,
    )

    def clean(self):
        super().clean()

        errors = {}

        if self.verification_status == self.VerificationStatus.VERIFIED:

            if not self.verified_at:
                errors["verified_at"] = (
                    "Verification date and time are required."
                )

            if not self.verified_by_id:
                errors["verified_by"] = (
                    "A staff reviewer is required."
                )
            elif not self.verified_by.is_staff:
                errors["verified_by"] = (
                    "Only staff members can verify documents."
                )

            if self.rejection_reason:
                errors["rejection_reason"] = (
                    "A verified document cannot have a rejection reason."
                )

        elif self.verification_status == self.VerificationStatus.REJECTED:

            if not (self.rejection_reason or "").strip():
                errors["rejection_reason"] = (
                    "A rejection reason is required."
                )

        elif self.verification_status == self.VerificationStatus.PENDING:

            if self.verified_at:
                errors["verified_at"] = (
                    "Pending documents cannot have a verification date."
                )

            if self.verified_by_id:
                errors["verified_by"] = (
                    "Pending documents cannot have a reviewer."
                )

            if self.rejection_reason:
                errors["rejection_reason"] = (
                    "Pending documents cannot have a rejection reason."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.get_document_type_display()} - "
            f"{self.driver.full_name}"
        )



class DriverBusiness(models.Model):

    class AssociationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACTIVE = "ACTIVE", "Active"
        INACTIVE = "INACTIVE", "Inactive"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    business = models.ForeignKey(
        Business,
        on_delete=models.PROTECT,
        related_name="driver_associations",
    )

    driver = models.ForeignKey(
        DriverProfile,
        on_delete=models.PROTECT,
        related_name="business_associations",
    )

    status = models.CharField(
        max_length=10,
        choices=AssociationStatus.choices,
        default=AssociationStatus.PENDING,
    )

    status_reason = models.TextField(
        blank=True,
    )

    join_date = models.DateField(
        null=True,
        blank=True,
    )

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="approved_driver_associations",
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["business", "driver"],
                name="unique_business_driver_association",
            ),
        ]

        ordering = ["-created_at"]

    def clean(self):
        super().clean()

        errors = {}

        self.status_reason = (self.status_reason or "").strip()

        if self.status == self.AssociationStatus.ACTIVE:

            if not self.join_date:
                errors["join_date"] = (
                    "Join date is required for an active association."
                )

            if not self.approved_by_id:
                errors["approved_by"] = (
                    "An approving user is required for an active association."
                )

            if not self.approved_at:
                errors["approved_at"] = (
                    "Approval date and time are required "
                    "for an active association."
                )

            if self.status_reason:
                errors["status_reason"] = (
                    "Active associations cannot have a deactivation reason."
                )

        elif self.status == self.AssociationStatus.PENDING:

            if self.join_date:
                errors["join_date"] = (
                    "Pending associations cannot have a join date."
                )

            if self.approved_by_id:
                errors["approved_by"] = (
                    "Pending associations cannot have an approver."
                )

            if self.approved_at:
                errors["approved_at"] = (
                    "Pending associations cannot have an approval date."
                )

            if self.status_reason:
                errors["status_reason"] = (
                    "Pending associations cannot have a deactivation reason."
                )

        elif self.status == self.AssociationStatus.INACTIVE:

            if not self.status_reason:
                errors["status_reason"] = (
                    "A reason is required when deactivating an association."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.driver.full_name} - "
            f"{self.business.business_name} "
            f"({self.get_status_display()})"
        )
