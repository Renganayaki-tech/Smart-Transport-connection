import re
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction

from rest_framework import serializers

from businesses.models import Business
from drivers.models import DriverProfile
from .models import Vehicle


class VehicleSerializer(serializers.ModelSerializer):

    business = serializers.PrimaryKeyRelatedField(
        queryset=Business.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )

    owner_driver = serializers.PrimaryKeyRelatedField(
        queryset=DriverProfile.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )

    vehicle_number = serializers.CharField(
        max_length=20,
        validators=[],
    )

    load_capacity_tonnes = serializers.DecimalField(
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    class Meta:
        model = Vehicle

        fields = [
            "id",
            "business",
            "owner_driver",
            "verification_status",
            "verification_reason",
            "reviewed_at",
            "is_active",
            "required_licence_class",
            "vehicle_number",
            "vehicle_type",
            "other_vehicle_type",
            "load_capacity_tonnes",
            "permit_type",
            "other_permit_type",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "verification_status",
            "verification_reason",
            "reviewed_at",
            "is_active",
            "required_licence_class",
            "created_at",
            "updated_at",
        ]

    def validate_business(self, business):

        request = self.context.get("request")

        if request is None or business.owner_id != request.user.id:
            raise serializers.ValidationError(
                "You do not have permission to use this business."
            )

        return business

    def validate_owner_driver(self, driver):
        request = self.context.get("request")
        if request is None or driver.user_id != request.user.id:
            raise serializers.ValidationError(
                "You can register a driver-owned vehicle only for your own driver profile."
            )
        return driver

    def validate_vehicle_number(self, value):

        normalized_number = re.sub(
            r"[\s-]+",
            "",
            value,
        ).upper()

        if not re.fullmatch(r"[A-Z0-9]+", normalized_number):
            raise serializers.ValidationError(
                "Vehicle number can contain only letters and numbers, "
                "with optional spaces or hyphens."
            )

        if len(normalized_number) > 20:
            raise serializers.ValidationError(
                "Vehicle number cannot exceed 20 characters "
                "after normalization."
            )

        existing_vehicles = Vehicle.objects.filter(
            vehicle_number=normalized_number
        )

        if self.instance:
            existing_vehicles = existing_vehicles.exclude(
                pk=self.instance.pk
            )

        if existing_vehicles.exists():
            raise serializers.ValidationError(
                "This vehicle registration number is already registered."
            )

        return normalized_number

    def validate(self, attrs):

        business = attrs.get("business", getattr(self.instance, "business", None))
        owner_driver = attrs.get("owner_driver", getattr(self.instance, "owner_driver", None))

        if bool(business) == bool(owner_driver):
            raise serializers.ValidationError({
                "owner": "Provide exactly one owner: business or owner_driver."
            })

        # A personal vehicle may only be registered after the driver's own
        # registration documents are approved. Business-owned vehicles follow
        # the business vehicle verification workflow instead.
        if owner_driver and not owner_driver.is_registration_ready:
            raise serializers.ValidationError({
                "owner_driver": (
                    "Your driver profile must be verified before registering a personal vehicle."
                )
            })

        if self.instance and (
            business != self.instance.business
            or owner_driver != self.instance.owner_driver
        ):
            raise serializers.ValidationError({
                "owner": "Vehicle ownership cannot be changed after registration."
            })

        # Verification is controlled by Main Admin, never by the owner API.
        attrs.pop("verification_status", None)
        attrs.pop("required_licence_class", None)

        vehicle_type = attrs.get(
            "vehicle_type",
            getattr(self.instance, "vehicle_type", None),
        )

        other_vehicle_type = attrs.get(
            "other_vehicle_type",
            getattr(self.instance, "other_vehicle_type", ""),
        )

        permit_type = attrs.get(
            "permit_type",
            getattr(self.instance, "permit_type", None),
        )

        other_permit_type = attrs.get(
            "other_permit_type",
            getattr(self.instance, "other_permit_type", ""),
        )

        return attrs

    def handle_model_validation_error(self, exc):

        if hasattr(exc, "message_dict"):
            errors = exc.message_dict
        else:
            errors = {
                "non_field_errors": exc.messages
            }

        raise serializers.ValidationError(errors)

    def handle_database_integrity_error(self, exc):

        error_message = str(exc).lower()

        if "vehicle_number" in error_message:
            raise serializers.ValidationError({
                "vehicle_number": (
                    "This vehicle registration number is already registered."
                )
            })

        raise serializers.ValidationError({
            "non_field_errors": (
                "The vehicle could not be saved because it conflicts "
                "with existing data."
            )
        })

    def create(self, validated_data):

        try:
            with transaction.atomic():
                return super().create(validated_data)

        except DjangoValidationError as exc:
            self.handle_model_validation_error(exc)

        except IntegrityError as exc:
            self.handle_database_integrity_error(exc)

    def update(self, instance, validated_data):

        try:
            with transaction.atomic():
                return super().update(instance, validated_data)

        except DjangoValidationError as exc:
            self.handle_model_validation_error(exc)

        except IntegrityError as exc:
            self.handle_database_integrity_error(exc)


class VehicleDocumentSerializer(serializers.ModelSerializer):
    import os
    document_file = serializers.FileField(write_only=True)
    document_file_name = serializers.SerializerMethodField()
    previous_version = serializers.UUIDField(source="previous_version_id", read_only=True)

    MAX_FILE_SIZE = 5 * 1024 * 1024
    ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
    ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png"}

    class Meta:
        from .models import VehicleDocument
        model = VehicleDocument
        fields = [
            "id", "document_type", "document_file", "document_file_name",
            "previous_version", "insurance_provider", "insurance_policy_number",
            "expiry_date", "verification_status",
            "uploaded_at", "verified_at", "rejection_reason",
        ]
        read_only_fields = [
            "id", "document_file_name", "previous_version", "verification_status",
            "uploaded_at", "verified_at", "rejection_reason",
        ]

    def get_document_file_name(self, obj):
        import os
        return os.path.basename(obj.document_file.name) if obj.document_file else None

    def validate_document_file(self, uploaded_file):
        import os

        # 1. Check file size
        if uploaded_file.size > self.MAX_FILE_SIZE:
            raise serializers.ValidationError(
                "Each document must be 5 MB or smaller."
            )

        # 2. Check extension
        extension = os.path.splitext(
            uploaded_file.name
        )[1].lower()

        if extension not in self.ALLOWED_EXTENSIONS:
            raise serializers.ValidationError(
                "Only PDF, JPG, JPEG and PNG files are allowed."
            )

        # 3. Check MIME type
        content_type = getattr(
            uploaded_file,
            "content_type",
            None,
        )

        if (
            content_type
            and content_type not in self.ALLOWED_CONTENT_TYPES
        ):
            raise serializers.ValidationError(
                "Unsupported file content type."
            )

        # 4. Validate actual file signature
        expected_signatures = {
            ".pdf": [b"%PDF-"],
            ".jpg": [b"\xff\xd8\xff"],
            ".jpeg": [b"\xff\xd8\xff"],
            ".png": [b"\x89PNG\r\n\x1a\n"],
        }

        uploaded_file.seek(0)
        file_header = uploaded_file.read(8)
        uploaded_file.seek(0)

        valid_signatures = expected_signatures[extension]

        if not any(
            file_header.startswith(signature)
            for signature in valid_signatures
        ):
            raise serializers.ValidationError(
                "The uploaded file content does not match its file extension."
            )

        return uploaded_file

    def validate(self, attrs):
        vehicle = self.context["vehicle"]
        document_type = attrs.get("document_type")
        expiry_date = attrs.get("expiry_date")
        insurance_provider = (attrs.get("insurance_provider") or "").strip()
        insurance_policy_number = (attrs.get("insurance_policy_number") or "").strip()
        if document_type == "INSURANCE":
            errors = {}
            if not expiry_date:
                errors["expiry_date"] = "Insurance expiry date is required."
            if not insurance_provider:
                errors["insurance_provider"] = "Insurance provider is required."
            if not insurance_policy_number:
                errors["insurance_policy_number"] = "Insurance policy number is required."
            if errors:
                raise serializers.ValidationError(errors)
        elif insurance_provider or insurance_policy_number:
            raise serializers.ValidationError({
                "insurance_provider": "Insurance details can only be supplied with an Insurance document."
            })
        if vehicle.owner_driver_id and not vehicle.owner_driver.is_registration_ready:
            raise serializers.ValidationError({
                "vehicle": "The driver profile must be verified before uploading personal vehicle documents."
            })
        return attrs

    def create(self, validated_data):
        from .models import VehicleDocument, Vehicle
        from .services import synchronize_vehicle_document_status
        vehicle = self.context["vehicle"]
        document_type = validated_data["document_type"]
        with transaction.atomic():
            previous = VehicleDocument.objects.select_for_update().filter(
                vehicle=vehicle, document_type=document_type,
            ).order_by("-uploaded_at", "-pk").first()
            document = VehicleDocument.objects.create(
                vehicle=vehicle, previous_version=previous, **validated_data,
            )
            locked_vehicle = Vehicle.objects.select_for_update().get(pk=vehicle.pk)
            # Any replacement of a required document invalidates the vehicle's
            # previous review. Its current status must return to Pending.
            synchronize_vehicle_document_status(
                locked_vehicle,
                reset_on_upload=document_type in [VehicleDocument.DocumentType.RC, VehicleDocument.DocumentType.INSURANCE],
            )
            return document


class VehicleDocumentVerificationSerializer(serializers.ModelSerializer):
    class Meta:
        from .models import VehicleDocument
        model = VehicleDocument
        fields = ["verification_status", "rejection_reason"]

    def validate(self, attrs):
        from .models import VehicleDocument
        latest = VehicleDocument.objects.filter(
            vehicle=self.instance.vehicle,
            document_type=self.instance.document_type,
        ).order_by("-uploaded_at", "-pk").first()
        if latest and latest.pk != self.instance.pk:
            raise serializers.ValidationError(
                "This document version is superseded. Only the latest upload can be reviewed."
            )
        if self.instance.verification_status == VehicleDocument.VerificationStatus.VERIFIED:
            raise serializers.ValidationError("A verified document cannot be modified. Upload a replacement instead.")
        new_status = attrs.get("verification_status")
        reason = attrs.get("rejection_reason", "").strip()
        if new_status not in [VehicleDocument.VerificationStatus.VERIFIED, VehicleDocument.VerificationStatus.REJECTED]:
            raise serializers.ValidationError({"verification_status": "Choose VERIFIED or REJECTED."})
        if new_status == VehicleDocument.VerificationStatus.REJECTED and not reason:
            raise serializers.ValidationError({"rejection_reason": "A rejection reason is required."})
        if new_status == VehicleDocument.VerificationStatus.VERIFIED and reason:
            raise serializers.ValidationError({"rejection_reason": "Verified documents cannot have a rejection reason."})
        return attrs

    def update(self, instance, validated_data):
        from django.utils import timezone
        from django.db import transaction
        from .services import synchronize_vehicle_document_status
        with transaction.atomic():
            instance.verification_status = validated_data["verification_status"]
            instance.rejection_reason = validated_data.get("rejection_reason", "")
            instance.verified_by = self.context["request"].user
            instance.verified_at = timezone.now()
            instance.save()
            synchronize_vehicle_document_status(instance.vehicle, reviewed_document=instance)
        return instance
