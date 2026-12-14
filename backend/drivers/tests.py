from datetime import date, timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from rest_framework.test import APITestCase

from accounts.models import User
from businesses.models import Business
from drivers.models import (
    DriverProfile,
    DriverDocument,
    DriverBusiness,
)
from trips.models import Trip
from vehicles.models import Vehicle, VehicleAssignment, VehicleDocument


class DriverBusinessDeactivateTests(APITestCase):

    def setUp(self):
        # Create the business owner.
        self.owner = User.objects.create_user(
            phone_number="+919100000001",
            email="owner@test.com",
            password="TestPassword123!",
        )

        # Create another owner to test access control.
        self.other_owner = User.objects.create_user(
            phone_number="+919100000002",
            email="otherowner@test.com",
            password="TestPassword123!",
        )

        # Create a staff user to verify dummy driver documents.
        self.staff_user = User.objects.create_superuser(
        phone_number="+919100000003",
        email="staff@test.com",
        password="TestPassword123!",
        )

        # Create the owner's business.
        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Test Transport",
            phone_number="+919100000001",
        )

        # Create the driver's user account.
        self.driver_user = User.objects.create_user(
            phone_number="+919100000004",
            email="driver@test.com",
            password="TestPassword123!",
        )

        # Create the driver profile.
        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Test Driver",
        )

        # Create dummy verified Driving Licence.
        self.create_verified_document(
            DriverDocument.DocumentType.DRIVING_LICENCE,
            "dummy_dl.pdf",
        )

        # Create dummy verified Aadhaar.
        self.create_verified_document(
            DriverDocument.DocumentType.AADHAAR,
            "dummy_aadhaar.pdf",
        )

        # Create an active driver-business association.
        self.association = DriverBusiness.objects.create(
            business=self.business,
            driver=self.driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=date.today(),
            approved_by=self.owner,
            approved_at=timezone.now(),
        )

        # Create a vehicle for trip tests.
        self.vehicle = Vehicle.objects.create(
            business=self.business,
            vehicle_number="TN09XY7777",
            vehicle_type=Vehicle.VehicleType.LORRY,
            load_capacity_tonnes=Decimal("16.25"),
            permit_type=Vehicle.PermitType.STATE,
        )

        self.vehicle.required_licence_class = "TEST_CLASS"
        # The test vehicle is approved only after its required documents exist.
        now = timezone.now()
        for doc_type in [VehicleDocument.DocumentType.RC, VehicleDocument.DocumentType.INSURANCE, VehicleDocument.DocumentType.PERMIT]:
            VehicleDocument.objects.create(
                vehicle=self.vehicle,
                document_type=doc_type,
                document_file=SimpleUploadedFile(f"{doc_type}_vehicle_test.pdf", b"%PDF-1.4 test", content_type="application/pdf"),
                expiry_date=(timezone.localdate() + timedelta(days=365) if doc_type in [VehicleDocument.DocumentType.INSURANCE, VehicleDocument.DocumentType.PERMIT] else None),
                verification_status=VehicleDocument.VerificationStatus.VERIFIED,
                verified_at=now,
                verified_by=self.staff_user,
            )
        self.vehicle.verification_status = Vehicle.VerificationStatus.VERIFIED
        self.vehicle.reviewed_by = self.staff_user
        self.vehicle.reviewed_at = now
        self.vehicle.save()

        self.vehicle_assignment = VehicleAssignment.objects.create(
            vehicle=self.vehicle,
            driver_business=self.association,
            status=VehicleAssignment.Status.ACTIVE,
            requested_by=self.owner,
            approved_by=self.owner,
            approved_at=timezone.now(),
        )

        self.deactivate_url = (
            f"/api/drivers/business-associations/"
            f"{self.association.id}/deactivate/"
        )

    def create_verified_document(self, document_type, filename):
        dummy_file = SimpleUploadedFile(
            filename,
            b"%PDF-1.4 dummy test document",
            content_type="application/pdf",
        )

        return DriverDocument.objects.create(
            driver=self.driver,
            document_type=document_type,
            document_file=dummy_file,
            verification_status=(
                DriverDocument.VerificationStatus.VERIFIED
            ),
            verified_at=timezone.now(),
            verified_by=self.staff_user,
                expiry_date=(
                    timezone.localdate() + timedelta(days=365)
                    if document_type == DriverDocument.DocumentType.DRIVING_LICENCE
                    else None
                ),
                licence_classes=(
                    ["TEST_CLASS"]
                    if document_type == DriverDocument.DocumentType.DRIVING_LICENCE
                    else []
                ),
        )

    def create_trip(self, trip_status):
        start_time = timezone.now() + timedelta(days=2)

        return Trip.objects.create(
            business=self.business,
            vehicle=self.vehicle,
            driver=self.driver,
            vehicle_assignment=self.vehicle_assignment,
            created_by=self.owner,
            customer_name="Test Customer",
            customer_phone="+919100000005",
            pickup_location="Chennai",
            drop_location="Coimbatore",
            goods_description="Test Goods",
            load_quantity=Decimal("5.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("15000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=trip_status,

        )

    def deactivate(self, user=None, reason="Driver left the business"):
        if user is not None:
            self.client.force_authenticate(user=user)

        return self.client.patch(
            self.deactivate_url,
            {"status_reason": reason},
            format="json",
        )

    def assert_association_active(self):
        self.association.refresh_from_db()
        self.assertEqual(
            self.association.status,
            DriverBusiness.AssociationStatus.ACTIVE,
        )

    def assert_association_inactive(self):
        self.association.refresh_from_db()
        self.assertEqual(
            self.association.status,
            DriverBusiness.AssociationStatus.INACTIVE,
        )

    def test_assigned_trip_blocks_deactivation(self):
        self.create_trip(Trip.Status.ASSIGNED)

        response = self.deactivate(self.owner)

        self.assertEqual(response.status_code, 400)
        self.assert_association_active()

    def test_in_progress_trip_blocks_deactivation(self):
        self.create_trip(Trip.Status.IN_PROGRESS)

        response = self.deactivate(self.owner)

        self.assertEqual(response.status_code, 400)
        self.assert_association_active()

    def test_draft_trip_allows_deactivation(self):
        self.create_trip(Trip.Status.DRAFT)

        response = self.deactivate(self.owner)

        self.assertEqual(response.status_code, 200)
        self.assert_association_inactive()

    def test_completed_trip_allows_deactivation(self):
        self.create_trip(Trip.Status.COMPLETED)

        response = self.deactivate(self.owner)

        self.assertEqual(response.status_code, 200)
        self.assert_association_inactive()

    def test_cancelled_trip_allows_deactivation(self):
        self.create_trip(Trip.Status.CANCELLED)

        response = self.deactivate(self.owner)

        self.assertEqual(response.status_code, 200)
        self.assert_association_inactive()

    def test_another_owner_cannot_deactivate_association(self):
        response = self.deactivate(self.other_owner)

        self.assertEqual(response.status_code, 404)
        self.assert_association_active()

    def test_missing_reason_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.deactivate_url,
            {"status_reason": ""},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assert_association_active()

    def test_unauthenticated_user_cannot_deactivate(self):
        self.client.force_authenticate(user=None)

        response = self.client.patch(
            self.deactivate_url,
            {"status_reason": "Test reason"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assert_association_active()


class DriverDocumentVersionTests(APITestCase):

    def setUp(self):
        self.driver_user = User.objects.create_user(
            phone_number="+919100000010",
            email="documentdriver@test.com",
            password="TestPassword123!",
        )

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Document Test Driver",
        )

        self.documents_url = "/api/drivers/documents/"

        self.client.force_authenticate(
            user=self.driver_user
        )

    def upload_document(self, filename):
        dummy_file = SimpleUploadedFile(
            filename,
            b"%PDF-1.4 dummy test document",
            content_type="application/pdf",
        )

        return self.client.post(
            self.documents_url,
            {
                "document_type": (
                    DriverDocument.DocumentType.DRIVING_LICENCE
                ),
                "document_file": dummy_file,
            },
            format="multipart",
        )

    def test_first_upload_creates_new_document(self):
        response = self.upload_document(
            "driving_licence_v1.pdf"
        )

        self.assertEqual(response.status_code, 201)

        document = DriverDocument.objects.get(
            id=response.data["id"]
        )

        self.assertEqual(document.driver, self.driver)

        self.assertIsNone(
            document.previous_version
        )

        self.assertEqual(
            document.verification_status,
            DriverDocument.VerificationStatus.PENDING,
        )

    def test_second_upload_links_to_previous_version(self):
        first_response = self.upload_document(
            "driving_licence_v1.pdf"
        )

        self.assertEqual(first_response.status_code, 201)

        first_document = DriverDocument.objects.get(
            id=first_response.data["id"]
        )

        second_response = self.upload_document(
            "driving_licence_v2.pdf"
        )

        self.assertEqual(second_response.status_code, 201)

        second_document = DriverDocument.objects.get(
            id=second_response.data["id"]
        )

        # Both versions must remain in the database.
        self.assertEqual(
            DriverDocument.objects.filter(
                driver=self.driver,
                document_type=(
                    DriverDocument.DocumentType.DRIVING_LICENCE
                ),
            ).count(),
            2,
        )

        # The second upload must link to the first.
        self.assertEqual(
            second_document.previous_version,
            first_document,
        )

        # A replacement must begin as pending.
        self.assertEqual(
            second_document.verification_status,
            DriverDocument.VerificationStatus.PENDING,
        )

        # The original document must remain unchanged.
        first_document.refresh_from_db()

        self.assertEqual(
            first_document.verification_status,
            DriverDocument.VerificationStatus.PENDING,
        )


    def test_rejected_document_can_be_replaced(self):
        # Create an earlier rejected document.
        old_file = SimpleUploadedFile(
            "rejected_dl.pdf",
            b"%PDF-1.4 old dummy document",
            content_type="application/pdf",
        )

        old_document = DriverDocument.objects.create(
            driver=self.driver,
            document_type=DriverDocument.DocumentType.DRIVING_LICENCE,
            document_file=old_file,
            verification_status=(
                DriverDocument.VerificationStatus.REJECTED
            ),
            rejection_reason="Document image is unclear.",
        )

        # Upload a replacement.
        response = self.upload_document(
            "replacement_dl.pdf"
        )

        self.assertEqual(response.status_code, 201)

        new_document = DriverDocument.objects.get(
            id=response.data["id"]
        )

        # New version must link to the rejected version.
        self.assertEqual(
            new_document.previous_version,
            old_document,
        )

        # New version must start as pending.
        self.assertEqual(
            new_document.verification_status,
            DriverDocument.VerificationStatus.PENDING,
        )

        # Old version must remain rejected.
        old_document.refresh_from_db()

        self.assertEqual(
            old_document.verification_status,
            DriverDocument.VerificationStatus.REJECTED,
        )

class DriverDocumentFileValidationTests(APITestCase):

    def setUp(self):
        self.driver_user = User.objects.create_user(
            phone_number="+919100000030",
            email="filevalidation@test.com",
            password="TestPassword123!",
        )

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="File Validation Driver",
        )

        self.documents_url = "/api/drivers/documents/"

        self.client.force_authenticate(
            user=self.driver_user
        )

    def upload_file(self, filename, file_content, content_type):
        uploaded_file = SimpleUploadedFile(
            filename,
            file_content,
            content_type=content_type,
        )

        return self.client.post(
            self.documents_url,
            {
                "document_type": (
                    DriverDocument.DocumentType.DRIVING_LICENCE
                ),
                "document_file": uploaded_file,
            },
            format="multipart",
        )

    def test_valid_pdf_is_accepted(self):
        response = self.upload_file(
            "valid_dl.pdf",
            b"%PDF-1.4 test content",
            "application/pdf",
        )

        self.assertEqual(response.status_code, 201)

    def test_valid_jpeg_signature_is_accepted(self):
        response = self.upload_file(
            "valid_photo.jpg",
            b"\xff\xd8\xff" + b"test image content",
            "image/jpeg",
        )

        self.assertEqual(response.status_code, 201)

    def test_valid_png_signature_is_accepted(self):
        response = self.upload_file(
            "valid_photo.png",
            b"\x89PNG\r\n\x1a\n" + b"test image content",
            "image/png",
        )

        self.assertEqual(response.status_code, 201)

    def test_text_file_renamed_as_pdf_is_rejected(self):
        response = self.upload_file(
            "fake_dl.pdf",
            b"This is a text file, not a PDF.",
            "application/pdf",
        )

        self.assertEqual(response.status_code, 400)

    def test_oversized_file_is_rejected(self):
        oversized_content = (
            b"%PDF-1.4" + b"A" * (5 * 1024 * 1024)
        )

        response = self.upload_file(
            "large_dl.pdf",
            oversized_content,
            "application/pdf",
        )

        self.assertEqual(response.status_code, 400)

class DriverDocumentVerificationTests(APITestCase):

    def setUp(self):
        self.driver_user = User.objects.create_user(
            phone_number="+919100000011",
            email="verifydriver@test.com",
            password="TestPassword123!",
        )

        self.staff_user = User.objects.create_user(
            phone_number="+919100000012",
            email="verifystaff@test.com",
            password="TestPassword123!",
        )
        self.staff_user.is_staff = True
        self.staff_user.save(update_fields=["is_staff"])

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Verification Test Driver",
        )

        dummy_file = SimpleUploadedFile(
            "verified_dl.pdf",
            b"%PDF-1.4 dummy test document",
            content_type="application/pdf",
        )

        self.document = DriverDocument.objects.create(
            driver=self.driver,
            document_type=DriverDocument.DocumentType.DRIVING_LICENCE,
            document_file=dummy_file,
            verification_status=(
                DriverDocument.VerificationStatus.VERIFIED
            ),
            verified_at=timezone.now(),
            verified_by=self.staff_user,
            expiry_date=timezone.localdate() + timedelta(days=365),
            licence_classes=["TEST_CLASS"],
        )

        self.verify_url = (
            f"/api/drivers/documents/{self.document.id}/verify/"
        )

    def test_verified_document_cannot_be_reverified(self):
        self.client.force_authenticate(
            user=self.staff_user
        )

        response = self.client.patch(
            self.verify_url,
            {
                "verification_status": (
                    DriverDocument.VerificationStatus.REJECTED
                ),
                "rejection_reason": "Testing document protection",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.document.refresh_from_db()

        self.assertEqual(
            self.document.verification_status,
            DriverDocument.VerificationStatus.VERIFIED,
        )

        self.assertEqual(
            self.document.rejection_reason,
            "",
        )


class DriverDocumentDownloadTests(APITestCase):

    def setUp(self):
        self.driver_user = User.objects.create_user(
            phone_number="+919100000020",
            email="downloaddriver@test.com",
            password="TestPassword123!",
        )

        self.other_driver_user = User.objects.create_user(
            phone_number="+919100000021",
            email="otherdriver@test.com",
            password="TestPassword123!",
        )

        self.staff_user = User.objects.create_user(
            phone_number="+919100000022",
            email="downloadstaff@test.com",
            password="TestPassword123!",
        )
        self.staff_user.is_staff = True
        self.staff_user.save(update_fields=["is_staff"])

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Download Test Driver",
        )

        self.other_driver = DriverProfile.objects.create(
            user=self.other_driver_user,
            full_name="Other Test Driver",
        )

        dummy_file = SimpleUploadedFile(
            "download_test.pdf",
            b"%PDF-1.4 dummy download document",
            content_type="application/pdf",
        )

        self.document = DriverDocument.objects.create(
            driver=self.driver,
            document_type=DriverDocument.DocumentType.DRIVING_LICENCE,
            document_file=dummy_file,
        )

        self.download_url = (
            f"/api/drivers/documents/{self.document.id}/download/"
        )

    def test_driver_can_download_own_document(self):
        self.client.force_authenticate(user=self.driver_user)

        response = self.client.get(self.download_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["X-Content-Type-Options"],
            "nosniff",
        )
        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )

    def test_another_driver_cannot_download_document(self):
        self.client.force_authenticate(user=self.other_driver_user)

        response = self.client.get(self.download_url)

        self.assertEqual(response.status_code, 404)

    def test_staff_can_download_document(self):
        self.client.force_authenticate(user=self.staff_user)

        response = self.client.get(self.download_url)

        self.assertEqual(response.status_code, 200)

    def test_unauthenticated_user_cannot_download_document(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.download_url)

        self.assertEqual(response.status_code, 401)

