from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from businesses.models import Business
from drivers.models import DriverDocument, DriverProfile
from vehicles.models import Vehicle
from .eligibility import (
    validate_driver_vehicle_licence,
    validate_vehicle_for_business,
)

User = get_user_model()


class DriverVehicleLicenceCompatibilityTests(TestCase):
    def setUp(self):
        self.staff_user = User.objects.create_superuser(
        phone_number="+919800001001",
        password="TestPassword123!",
        )
        self.owner = User.objects.create_user(
            phone_number="+919800001002",
            password="TestPassword123!",
        )
        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Compatibility Test Transport",
            phone_number="+919800001003",
        )
        self.driver_user = User.objects.create_user(
            phone_number="+919800001004",
            password="TestPassword123!",
        )
        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Compatibility Test Driver",
        )
        self.licence = DriverDocument.objects.create(
            driver=self.driver,
            document_type=DriverDocument.DocumentType.DRIVING_LICENCE,
            document_file=SimpleUploadedFile(
                "test-dl.pdf", b"%PDF-1.4 dummy test", content_type="application/pdf"
            ),
            verification_status=DriverDocument.VerificationStatus.VERIFIED,
            expiry_date=timezone.localdate() + timedelta(days=365),
            licence_classes=["MCWG"],
            verified_at=timezone.now(),
            verified_by=self.staff_user,
        )
        self.vehicle = Vehicle.objects.create(
            business=self.business,
            vehicle_number="TN99AB1001",
            vehicle_type=Vehicle.VehicleType.LORRY,
            load_capacity_tonnes="10.00",
            permit_type=Vehicle.PermitType.STATE,
            required_licence_class="HMV",
        )

    def test_two_wheeler_only_licence_is_rejected_for_goods_vehicle(self):
        with self.assertRaisesMessage(
            ValidationError,
            "Driver's verified Driving Licence is not compatible with this vehicle.",
        ):
            validate_driver_vehicle_licence(self.driver, self.vehicle)

    def test_matching_verified_licence_class_is_accepted(self):
        self.licence.licence_classes = ["HMV", "MCWG"]
        self.licence.save()
        self.assertIsNone(
            validate_driver_vehicle_licence(self.driver, self.vehicle)
        )

    
    def test_vehicle_without_required_class_is_accepted_with_valid_licence(self):
        self.vehicle.required_licence_class = ""
        self.vehicle.save()

        self.assertIsNone(
            validate_driver_vehicle_licence(self.driver, self.vehicle)
        )



class DriverAndSelectedVehicleEligibilityScenarioTests(TestCase):
    """The driver's own vehicle state must not block a verified business vehicle."""

    def setUp(self):
        from drivers.models import DriverBusiness
        from vehicles.models import VehicleDocument, VehicleAssignment

        self.staff = User.objects.create_superuser(
            phone_number="+919800001101", password="TestPassword123!"
        )
        self.owner = User.objects.create_user(
            phone_number="+919800001102", password="TestPassword123!"
        )
        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Eligibility Scenario Business",
            phone_number="+919800001103",
        )
        self.driver_user = User.objects.create_user(
            phone_number="+919800001104", password="TestPassword123!"
        )
        self.driver = DriverProfile.objects.create(
            user=self.driver_user, full_name="Scenario Driver"
        )
        now = timezone.now()
        for document_type in [
            DriverDocument.DocumentType.DRIVING_LICENCE,
            DriverDocument.DocumentType.AADHAAR,
        ]:
            DriverDocument.objects.create(
                driver=self.driver,
                document_type=document_type,
                document_file=SimpleUploadedFile(
                    f"scenario_{document_type}.pdf", b"%PDF-1.4 test", content_type="application/pdf"
                ),
                verification_status=DriverDocument.VerificationStatus.VERIFIED,
                verified_at=now,
                verified_by=self.staff,
                expiry_date=(timezone.localdate() + timedelta(days=365)
                    if document_type == DriverDocument.DocumentType.DRIVING_LICENCE else None),
                licence_classes=( ["TEST_CLASS"] if document_type == DriverDocument.DocumentType.DRIVING_LICENCE else [] ),
            )
        self.association = DriverBusiness.objects.create(
            business=self.business,
            driver=self.driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=timezone.localdate(),
            approved_by=self.owner,
            approved_at=now,
        )

        self.business_vehicle = Vehicle.objects.create(
            business=self.business,
            vehicle_number="TN98SC1101",
            vehicle_type=Vehicle.VehicleType.LORRY,
            load_capacity_tonnes="10.00",
            permit_type=Vehicle.PermitType.STATE,
            required_licence_class="TEST_CLASS",
        )
        for document_type in [
            VehicleDocument.DocumentType.RC,
            VehicleDocument.DocumentType.INSURANCE,
            VehicleDocument.DocumentType.PERMIT,
        ]:
            VehicleDocument.objects.create(
                vehicle=self.business_vehicle,
                document_type=document_type,
                document_file=SimpleUploadedFile(
                    f"scenario_{document_type}.pdf", b"%PDF-1.4 test", content_type="application/pdf"
                ),
                expiry_date=(timezone.localdate() + timedelta(days=365)
                    if document_type in [VehicleDocument.DocumentType.INSURANCE, VehicleDocument.DocumentType.PERMIT] else None),
                verification_status=VehicleDocument.VerificationStatus.VERIFIED,
                verified_at=now,
                verified_by=self.staff,
            )
        self.business_vehicle.verification_status = Vehicle.VerificationStatus.VERIFIED
        self.business_vehicle.reviewed_by = self.staff
        self.business_vehicle.reviewed_at = now
        self.business_vehicle.save()

        self.personal_vehicle = Vehicle.objects.create(
            owner_driver=self.driver,
            vehicle_number="TN98SC1102",
            vehicle_type=Vehicle.VehicleType.LORRY,
            load_capacity_tonnes="10.00",
            permit_type=Vehicle.PermitType.STATE,
        )

    def test_verified_driver_can_use_verified_business_vehicle_when_personal_vehicle_pending(self):
        self.assertIsNone(
            validate_vehicle_for_business(self.business_vehicle, self.business, self.driver)
        )

    def test_unverified_driver_cannot_use_verified_business_vehicle(self):
        latest_identity = self.driver.documents.filter(
            document_type=DriverDocument.DocumentType.AADHAAR
        ).order_by("-uploaded_at", "-pk").first()
        latest_identity.verification_status = DriverDocument.VerificationStatus.PENDING
        latest_identity.verified_at = None
        latest_identity.verified_by = None
        latest_identity.save()
        with self.assertRaisesMessage(ValidationError, "Driver is inactive or not fully verified."):
            validate_vehicle_for_business(self.business_vehicle, self.business, self.driver)

    def test_driver_cannot_use_pending_personal_vehicle(self):
        with self.assertRaisesMessage(ValidationError, "Selected vehicle has not been independently verified."):
            validate_vehicle_for_business(self.personal_vehicle, self.business, self.driver)
