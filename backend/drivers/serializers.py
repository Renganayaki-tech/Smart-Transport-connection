import os

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from accounts.managers import normalize_phone_number
from businesses.models import Business
from vehicles.models import Vehicle

from .models import (
    DriverProfile,
    DriverDocument,
    DriverBusiness,
)


class DriverProfileSerializer(serializers.ModelSerializer):

    is_registration_ready = serializers.BooleanField(
        read_only=True,
    )

    class Meta:
        model = DriverProfile
        fields = [
        "id",
        "full_name",
        "additional_contact_number",
        "is_active",
        "is_registration_ready",
        "created_at",
        "updated_at",
    ]

    read_only_fields = [
        "id",
        "is_active",
        "is_registration_ready",
        "created_at",
        "updated_at",
    ]

    def validate_full_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Full name cannot be empty."
            )

        return value

    def validate_additional_contact_number(self, value):
        if not value:
            return ""

        try:
            value = normalize_phone_number(value)
        except Exception:
            raise serializers.ValidationError(
                "Enter a valid phone number with country code."
            )

        request = self.context.get("request")

        if request and value == request.user.phone_number:
            raise serializers.ValidationError(
                "Additional contact number cannot be the primary phone number."
            )

        return value

    def create(self, validated_data):
        request = self.context["request"]

        return DriverProfile.objects.create(
            user=request.user,
            **validated_data
        )


class DriverDocumentSerializer(serializers.ModelSerializer):

    document_file = serializers.FileField(
        write_only=True,
    )

    document_file_name = serializers.SerializerMethodField()
    previous_version = serializers.UUIDField(
    source="previous_version_id",
    read_only=True,
    )

    MAX_FILE_SIZE = 5 * 1024 * 1024

    ALLOWED_EXTENSIONS = [
        ".pdf",
        ".jpg",
        ".jpeg",
        ".png",
    ]

    ALLOWED_CONTENT_TYPES = [
        "application/pdf",
        "image/jpeg",
        "image/jpg",
        "image/png",
    ]

    class Meta:
        model = DriverDocument
        fields = [
            "id",
            "document_type",
            "document_file",
            "document_file_name",
            "previous_version",
            "verification_status",
            "expiry_date",
            "licence_classes",
            "uploaded_at",
            "verified_at",
            "rejection_reason",
        ]

        read_only_fields = [
            "id",
            "document_file_name",
            "previous_version",
            "verification_status",
            "expiry_date",
            "licence_classes",
            "uploaded_at",
            "verified_at",
            "rejection_reason",
        ]

    def get_document_file_name(self, obj):
        if obj.document_file:
            return os.path.basename(obj.document_file.name)

        return None

    
    def validate_document_file(self, uploaded_file):

        # 1. Check maximum file size.
        if uploaded_file.size > self.MAX_FILE_SIZE:
            raise serializers.ValidationError(
                "Each document must be 5 MB or smaller."
            )

        # 2. Check file extension first.
        extension = os.path.splitext(
            uploaded_file.name
        )[1].lower()

        if extension not in self.ALLOWED_EXTENSIONS:
            raise serializers.ValidationError(
                "Only PDF, JPG, JPEG and PNG files are allowed."
            )

        # 3. Check content type.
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

        # 4. Check actual file signature.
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
        request = self.context.get("request")

        if not request or not DriverProfile.objects.filter(
            user=request.user
        ).exists():
            raise serializers.ValidationError(
                "Create your driver profile before uploading documents."
            )

        return attrs

    
    def create(self, validated_data):
        request = self.context["request"]

        driver = DriverProfile.objects.get(
            user=request.user
        )

        document_type = validated_data["document_type"]

        # Find the latest uploaded document of this type.
        previous_document = (
            DriverDocument.objects
            .filter(
                driver=driver,
                document_type=document_type,
            )
            .order_by("-uploaded_at", "-pk")
            .first()
        )

        # Create a new record and link it to the previous version.
        return DriverDocument.objects.create(
            driver=driver,
            previous_version=previous_document,
            **validated_data
        )



class DriverDocumentVerificationSerializer(serializers.ModelSerializer):

    class Meta:
        model = DriverDocument
        fields = [
            "id",
            "verification_status",
            "rejection_reason",
            "expiry_date",
            "licence_classes",
            "verified_at",
            "verified_by",
        ]

        read_only_fields = [
            "id",
            "verified_at",
            "verified_by",
        ]

    def validate(self, attrs):
        
        # A verified document is permanently locked.
        if (
            self.instance
            and self.instance.verification_status
            == DriverDocument.VerificationStatus.VERIFIED
        ):
            raise serializers.ValidationError(
                "A verified document cannot be modified. "
                "Please upload a replacement instead."
            )


        verification_status = attrs.get(
            "verification_status"
        )

        rejection_reason = attrs.get(
            "rejection_reason",
            "",
        )

        if verification_status not in [
            DriverDocument.VerificationStatus.VERIFIED,
            DriverDocument.VerificationStatus.REJECTED,
        ]:
            raise serializers.ValidationError({
                "verification_status": (
                    "Choose VERIFIED or REJECTED."
                )
            })

        if verification_status == DriverDocument.VerificationStatus.REJECTED:
            if not rejection_reason.strip():
                raise serializers.ValidationError({
                    "rejection_reason": (
                        "A rejection reason is required."
                    )
                })

        if verification_status == DriverDocument.VerificationStatus.VERIFIED:
            if self.instance.document_type == DriverDocument.DocumentType.DRIVING_LICENCE:
                expiry_date = attrs.get("expiry_date", self.instance.expiry_date)
                licence_classes = attrs.get("licence_classes", self.instance.licence_classes)
                if not expiry_date:
                    raise serializers.ValidationError({
                        "expiry_date": "Enter the Driving Licence expiry date."
                    })
                if expiry_date < timezone.localdate():
                    raise serializers.ValidationError({
                        "expiry_date": "An expired Driving Licence cannot be verified."
                    })
                if not isinstance(licence_classes, list) or not licence_classes:
                    raise serializers.ValidationError({
                        "licence_classes": "Provide at least one verified licence class code."
                    })
                attrs["licence_classes"] = sorted({
                    str(code).strip().upper()
                    for code in licence_classes
                    if str(code).strip()
                })
                if not attrs["licence_classes"]:
                    raise serializers.ValidationError({
                        "licence_classes": "Provide at least one valid licence class code."
                    })
            if rejection_reason.strip():
                raise serializers.ValidationError({
                    "rejection_reason": (
                        "A verified document cannot have a rejection reason."
                    )
                })

        return attrs

    def update(self, instance, validated_data):

        request = self.context["request"]

        instance.verification_status = validated_data[
            "verification_status"
        ]

        instance.rejection_reason = validated_data.get(
            "rejection_reason",
            "",
        )

        if instance.document_type == DriverDocument.DocumentType.DRIVING_LICENCE:
            if "expiry_date" in validated_data:
                instance.expiry_date = validated_data["expiry_date"]
            if "licence_classes" in validated_data:
                instance.licence_classes = validated_data["licence_classes"]

        instance.verified_by = request.user
        instance.verified_at = timezone.now()

        instance.save()

        return instance


class DriverBusinessCreateSerializer(serializers.Serializer):

    business = serializers.PrimaryKeyRelatedField(
        queryset=Business.objects.filter(is_active=True),
    )

    driver = serializers.PrimaryKeyRelatedField(
        queryset=DriverProfile.objects.filter(is_active=True),
        required=False,
    )
    invited_vehicle = serializers.PrimaryKeyRelatedField(
        queryset=Vehicle.objects.filter(is_active=True, verification_status="VERIFIED", business__is_active=True),
        required=False,
    )

    def validate(self, attrs):

        request = self.context.get("request")

        if not request:
            raise serializers.ValidationError(
                "Request context is required."
            )

        business = attrs["business"]
        selected_driver = attrs.get("driver")

        # Owner-initiated invitation:
        # The owner must explicitly provide the driver ID.
        if selected_driver is not None:

            if business.owner_id != request.user.id:
                raise serializers.ValidationError({
                    "driver": (
                        "Only this business's owner can invite a driver."
                    )
                })

            attrs["association_driver"] = selected_driver
            if not selected_driver.is_registration_ready:
                raise serializers.ValidationError({"driver": "Only verified, registration-ready drivers can receive hiring invitations."})
            attrs["association_initiated_by"] = DriverBusiness.InitiatedBy.BUSINESS_OWNER

        else:
            # Driver-initiated request:
            # The driver is identified from the logged-in account.
            try:
                driver = DriverProfile.objects.get(
                    user=request.user,
                    is_active=True,
                )
            except DriverProfile.DoesNotExist:
                raise serializers.ValidationError({
                    "driver": (
                        "You need an active driver profile to request "
                        "a business association."
                    )
                })

            attrs["association_driver"] = driver
            attrs["association_initiated_by"] = DriverBusiness.InitiatedBy.DRIVER

        return attrs

    def create(self, validated_data):

        business = validated_data["business"]
        driver = validated_data["association_driver"]
        initiated_by = validated_data.get("association_initiated_by", DriverBusiness.InitiatedBy.DRIVER)
        invited_vehicle = validated_data.get("invited_vehicle")

        try:
            with transaction.atomic():

                association = (
                    DriverBusiness.objects
                    .select_for_update()
                    .filter(
                        business=business,
                        driver=driver,
                    )
                    .first()
                )

                if association:

                    if (
                        association.status
                        == DriverBusiness.AssociationStatus.ACTIVE
                    ):
                        raise serializers.ValidationError({
                            "detail": (
                                "This driver is already associated "
                                "with the business."
                            )
                        })

                    if (
                        association.status
                        == DriverBusiness.AssociationStatus.PENDING
                    ):
                        raise serializers.ValidationError({
                            "detail": (
                                "An association request is already pending."
                            )
                        })

                    # Reopen an inactive association.
                    # Approval must happen again.
                    association.status = (
                        DriverBusiness.AssociationStatus.PENDING
                    )
                    association.status_reason = ""
                    association.initiated_by = initiated_by
                    association.invited_vehicle = invited_vehicle
                    association.join_date = None
                    association.approved_by = None
                    association.approved_at = None
                    association.save()

                else:

                    association = DriverBusiness.objects.create(
                        business=business,
                        driver=driver,
                        status=DriverBusiness.AssociationStatus.PENDING,
                        initiated_by=initiated_by,
                        invited_vehicle=invited_vehicle,
                    )

                return association

        except IntegrityError:
            raise serializers.ValidationError({
                "detail": (
                    "This association already exists. "
                    "Please refresh and try again."
                )
            })


class DriverBusinessReadSerializer(serializers.ModelSerializer):
    business_name = serializers.CharField(source="business.business_name", read_only=True)

    class Meta:
        model = DriverBusiness
        fields = [
            "id",
            "business",
            "business_name",
            "driver",
            "status",
            "status_reason",
            "initiated_by",
            "invited_vehicle",
            "join_date",
            "approved_by",
            "approved_at",
            "created_at",
            "updated_at",
        ]

        read_only_fields = fields
