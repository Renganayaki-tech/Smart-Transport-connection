from datetime import timedelta

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from rest_framework import status
from rest_framework.test import APIClient

from businesses.models import Business
from drivers.models import (
    DriverProfile,
    DriverDocument,
    DriverBusiness,
)
from trips.models import Trip
from drivers.models import (
    DriverProfile,
    DriverDocument,
    DriverBusiness,
)
from vehicles.models import Vehicle, VehicleAssignment, VehicleDocument
from vehicles.services import synchronize_vehicle_document_status


User = get_user_model()


class VehicleDeactivationTests(TestCase):

    def setUp(self):
        self.client = APIClient()

        # Create the business owner.
        self.owner = User.objects.create_user(
            phone_number="+919555555551",
            password="TestPassword123!",
        )

        # Create another owner to test access control.
        self.other_owner = User.objects.create_user(
            phone_number="+919555555552",
            password="TestPassword123!",
        )

        # Create a staff user for document verification.
        self.staff_user = User.objects.create_superuser(
        phone_number="+919555555553",
        password="TestPassword123!",
        )
        # Create the owner's business.
        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Vehicle Test Transport",
            phone_number="+919555555554",
        )

        # Create a vehicle.
        self.vehicle = Vehicle.objects.create(
            business=self.business,
            vehicle_number="TN50AA1234",
            vehicle_type=Vehicle.VehicleType.LORRY,
            load_capacity_tonnes="16.00",
            permit_type=Vehicle.PermitType.STATE,
        )

        # Create a driver account and profile.
        self.driver_user = User.objects.create_user(
            phone_number="+919555555555",
            password="TestPassword123!",
        )

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Vehicle Test Driver",
        )

        # Create verified dummy driving licence and Aadhaar documents.
        now = timezone.now()

        document_types = [
            DriverDocument.DocumentType.DRIVING_LICENCE,
            DriverDocument.DocumentType.AADHAAR,
        ]

        for document_type in document_types:
            dummy_file = SimpleUploadedFile(
                f"{document_type}_test.pdf",
                b"%PDF-1.4 ManiLoad dummy test document",
                content_type="application/pdf",
            )

            DriverDocument.objects.create(
                driver=self.driver,
                document_type=document_type,
                document_file=dummy_file,
                verification_status=(
                    DriverDocument.VerificationStatus.VERIFIED
                ),
                verified_at=now,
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

        # Associate the verified driver with the business.
        self.association = DriverBusiness.objects.create(
            business=self.business,
            driver=self.driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=timezone.localdate(),
            approved_by=self.owner,
            approved_at=now,
        )
        # Verified current required vehicle documents for eligibility tests.
        for doc_type in [
            VehicleDocument.DocumentType.RC,
            VehicleDocument.DocumentType.INSURANCE,
            VehicleDocument.DocumentType.PERMIT,
        ]:
            VehicleDocument.objects.create(
                vehicle=self.vehicle,
                document_type=doc_type,
                document_file=SimpleUploadedFile(
                    f"{doc_type}_verified.pdf",
                    b"%PDF-1.4 test document",
                    content_type="application/pdf",
                ),
                expiry_date=(timezone.localdate() + timedelta(days=365)
                    if doc_type in [VehicleDocument.DocumentType.INSURANCE, VehicleDocument.DocumentType.PERMIT]
                    else None),
                verification_status=VehicleDocument.VerificationStatus.VERIFIED,
                verified_at=now,
                verified_by=self.staff_user,
            )
        self.vehicle.required_licence_class = "TEST_CLASS"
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
            approved_at=now,
        )



        # Authenticate as the business owner.
        self.client.force_authenticate(user=self.owner)

        self.delete_url = (
            f"/api/vehicles/{self.vehicle.id}/"
        )

    def create_trip(self, trip_status):
        """
        Create a trip using the test vehicle and verified driver.
        """

        start_time = timezone.now() + timedelta(days=1)
        end_time = start_time + timedelta(hours=5)

        return Trip.objects.create(
            business=self.business,
            vehicle=self.vehicle,
            vehicle_assignment=self.vehicle_assignment,
            driver=self.driver,
            created_by=self.owner,
            customer_name="Test Customer",
            customer_phone="9876543210",
            pickup_location="Chennai",
            drop_location="Madurai",
            goods_description="Rice bags",
            load_quantity="10.00",
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent="15000.00",
            planned_start_datetime=start_time,
            planned_end_datetime=end_time,
            status=trip_status,
        )

    def test_deactivation_is_blocked_for_assigned_trip(self):
        self.create_trip(Trip.Status.ASSIGNED)

        response = self.client.delete(self.delete_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.vehicle.refresh_from_db()

        self.assertTrue(self.vehicle.is_active)

        self.assertIn(
            "Assigned or In Progress",
            response.data["detail"],
        )

    def test_deactivation_is_blocked_for_in_progress_trip(self):
        self.create_trip(Trip.Status.IN_PROGRESS)

        response = self.client.delete(self.delete_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.vehicle.refresh_from_db()

        self.assertTrue(self.vehicle.is_active)

    def test_deactivation_is_allowed_for_draft_trip(self):
        self.create_trip(Trip.Status.DRAFT)

        response = self.client.delete(self.delete_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.vehicle.refresh_from_db()

        self.assertFalse(self.vehicle.is_active)

    def test_deactivation_is_allowed_for_completed_trip(self):
        self.create_trip(Trip.Status.COMPLETED)

        response = self.client.delete(self.delete_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.vehicle.refresh_from_db()

        self.assertFalse(self.vehicle.is_active)

    def test_deactivation_is_allowed_for_cancelled_trip(self):
        self.create_trip(Trip.Status.CANCELLED)

        response = self.client.delete(self.delete_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.vehicle.refresh_from_db()

        self.assertFalse(self.vehicle.is_active)

    def test_another_owner_cannot_deactivate_vehicle(self):
        self.client.force_authenticate(user=self.other_owner)

        response = self.client.delete(self.delete_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.vehicle.refresh_from_db()

        self.assertTrue(self.vehicle.is_active)

    def test_unauthenticated_user_cannot_deactivate_vehicle(self):
        self.client.force_authenticate(user=None)

        response = self.client.delete(self.delete_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.vehicle.refresh_from_db()

        self.assertTrue(self.vehicle.is_active)


class VehicleMainAdminVerificationModelTests(TestCase):
    def setUp(self):
        self.staff_user = User.objects.create_superuser(
        phone_number="+919555555556",
        password="TestPassword123!",
        )
        self.owner = User.objects.create_user(
            phone_number="+919555555557",
            password="TestPassword123!",
        )
        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Vehicle Verification Test Transport",
            phone_number="+919555555558",
        )

    def make_vehicle(self):
        return Vehicle(
            business=self.business,
            vehicle_number="TN50AA9988",
            vehicle_type=Vehicle.VehicleType.LORRY,
            load_capacity_tonnes="12.00",
            permit_type=Vehicle.PermitType.STATE,
        )

    def test_verified_vehicle_requires_admin_review_metadata_and_dl_class(self):
        vehicle = self.make_vehicle()
        vehicle.verification_status = Vehicle.VerificationStatus.VERIFIED
        with self.assertRaises(ValidationError):
            vehicle.full_clean()

    def test_verified_vehicle_accepts_admin_review_metadata_when_documents_verified(self):
        vehicle = self.make_vehicle()
        vehicle.save()
        now = timezone.now()
        for doc_type in [
            VehicleDocument.DocumentType.RC,
            VehicleDocument.DocumentType.INSURANCE,
            VehicleDocument.DocumentType.PERMIT,
        ]:
            VehicleDocument.objects.create(
                vehicle=vehicle,
                document_type=doc_type,
                document_file=SimpleUploadedFile(
                    f"{doc_type}_verified.pdf",
                    b"%PDF-1.4 test document",
                    content_type="application/pdf",
                ),
                expiry_date=(timezone.localdate() + timedelta(days=365)
                    if doc_type in [VehicleDocument.DocumentType.INSURANCE, VehicleDocument.DocumentType.PERMIT]
                    else None),
                verification_status=VehicleDocument.VerificationStatus.VERIFIED,
                verified_at=now,
                verified_by=self.staff_user,
            )
        vehicle.verification_status = Vehicle.VerificationStatus.VERIFIED
        vehicle.required_licence_class = "HMV"
        vehicle.reviewed_by = self.staff_user
        vehicle.reviewed_at = now
        vehicle.full_clean()

    def test_rejected_vehicle_requires_reason(self):
        vehicle = self.make_vehicle()
        vehicle.verification_status = Vehicle.VerificationStatus.REJECTED
        vehicle.reviewed_by = self.staff_user
        vehicle.reviewed_at = timezone.now()
        with self.assertRaises(ValidationError):
            vehicle.full_clean()


class VehicleDocumentVersionWorkflowTests(VehicleDeactivationTests):
    """Regression tests for current-version document review and vehicle status."""

    def get_current_document(self, document_type):
        return VehicleDocument.objects.filter(
            vehicle=self.vehicle,
            document_type=document_type,
        ).order_by("-uploaded_at", "-pk").first()

    def upload_replacement(self, document_type, filename):
        url = f"/api/vehicles/{self.vehicle.id}/documents/"
        payload = {
            "document_type": document_type,
            "document_file": SimpleUploadedFile(
                filename,
                b"%PDF-1.4 replacement document",
                content_type="application/pdf",
            ),
        }
        if document_type in [VehicleDocument.DocumentType.INSURANCE, VehicleDocument.DocumentType.PERMIT]:
            payload["expiry_date"] = (timezone.localdate() + timedelta(days=365)).isoformat()
        return self.client.post(url, payload, format="multipart")

    def test_replacement_upload_resets_vehicle_to_pending_and_creates_version(self):
        old_document = self.get_current_document(VehicleDocument.DocumentType.RC)
        response = self.upload_replacement(VehicleDocument.DocumentType.RC, "new_rc.pdf")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.verification_status, Vehicle.VerificationStatus.PENDING)
        new_document = VehicleDocument.objects.get(pk=response.data["id"])
        self.assertEqual(new_document.verification_status, VehicleDocument.VerificationStatus.PENDING)
        self.assertEqual(new_document.previous_version_id, old_document.id)
        self.assertEqual(old_document.verification_status, VehicleDocument.VerificationStatus.VERIFIED)

    def test_superseded_document_cannot_be_reviewed(self):
        old_document = self.get_current_document(VehicleDocument.DocumentType.RC)
        response = self.upload_replacement(VehicleDocument.DocumentType.RC, "new_rc_for_review.pdf")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.client.force_authenticate(user=self.staff_user)
        verify_url = f"/api/vehicles/documents/{old_document.id}/verify/"
        review_response = self.client.patch(
            verify_url,
            {"verification_status": VehicleDocument.VerificationStatus.VERIFIED},
            format="json",
        )
        self.assertEqual(review_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_rejecting_latest_required_document_rejects_vehicle(self):
        response = self.upload_replacement(VehicleDocument.DocumentType.RC, "rc_to_reject.pdf")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.client.force_authenticate(user=self.staff_user)
        latest_document_id = response.data["id"]
        review_response = self.client.patch(
            f"/api/vehicles/documents/{latest_document_id}/verify/",
            {
                "verification_status": VehicleDocument.VerificationStatus.REJECTED,
                "rejection_reason": "Document image is not readable.",
            },
            format="json",
        )
        self.assertEqual(review_response.status_code, status.HTTP_200_OK)
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.verification_status, Vehicle.VerificationStatus.REJECTED)
        self.assertIn("not readable", self.vehicle.verification_reason)

    def test_current_documents_endpoint_hides_old_versions_by_default(self):
        old_document = self.get_current_document(VehicleDocument.DocumentType.RC)
        response = self.upload_replacement(VehicleDocument.DocumentType.RC, "new_rc_for_list.pdf")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        url = f"/api/vehicles/{self.vehicle.id}/documents/"
        current_response = self.client.get(url)
        history_response = self.client.get(url + "?history=1")
        self.assertEqual(current_response.status_code, status.HTTP_200_OK)
        self.assertEqual(history_response.status_code, status.HTTP_200_OK)
        current_ids = {item["id"] for item in current_response.data}
        history_ids = {item["id"] for item in history_response.data}
        self.assertNotIn(str(old_document.id), current_ids)
        self.assertIn(str(old_document.id), history_ids)


class PersonalVehicleRegistrationEligibilityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            phone_number="+919555555590",
            password="TestPassword123!",
        )
        self.driver = DriverProfile.objects.create(
            user=self.user,
            full_name="Unverified Vehicle Owner",
        )
        self.client.force_authenticate(user=self.user)

    def test_unverified_driver_cannot_register_personal_vehicle(self):
        response = self.client.post(
            "/api/vehicles/create/",
            {
                "owner_driver": str(self.driver.id),
                "vehicle_number": "TN10UN1234",
                "vehicle_type": "LORRY",
                "load_capacity_tonnes": "10.00",
                "permit_type": "STATE",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("owner_driver", response.data)
        self.assertFalse(Vehicle.objects.filter(vehicle_number="TN10UN1234").exists())

    def test_unverified_driver_cannot_upload_personal_vehicle_documents(self):
        vehicle = Vehicle.objects.create(
            owner_driver=self.driver,
            vehicle_number="TN10UN1235",
            vehicle_type="LORRY",
            load_capacity_tonnes="10.00",
            permit_type="STATE",
        )
        response = self.client.post(
            f"/api/vehicles/{vehicle.id}/documents/",
            {
                "document_type": VehicleDocument.DocumentType.RC,
                "document_file": SimpleUploadedFile(
                    "unverified_driver_rc.pdf",
                    b"%PDF-1.4 dummy test document",
                    content_type="application/pdf",
                ),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(VehicleDocument.objects.filter(vehicle=vehicle).exists())


class DriverOwnedVehicleDocumentAutoVerificationTests(TestCase):
    def setUp(self):
        self.staff_user = User.objects.create_superuser(
            phone_number="+919555555590", password="TestPassword123!"
        )
        owner = User.objects.create_user(
            phone_number="+919555555591", password="TestPassword123!"
        )
        driver_user = User.objects.create_user(
            phone_number="+919555555592", password="TestPassword123!"
        )
        self.driver = DriverProfile.objects.create(
            user=driver_user, full_name="Driver Owned Vehicle Test"
        )
        self.vehicle = Vehicle.objects.create(
            owner_driver=self.driver,
            vehicle_number="TN99ZZ0001",
            vehicle_type=Vehicle.VehicleType.LORRY,
            load_capacity_tonnes="10.00",
            required_licence_class="TEST_CLASS",
        )

    def test_driver_owned_vehicle_auto_verifies_after_latest_rc_and_insurance_verified(self):
        now = timezone.now()
        for doc_type, expiry in [
            (VehicleDocument.DocumentType.RC, None),
            (VehicleDocument.DocumentType.INSURANCE, timezone.localdate() + timedelta(days=365)),
        ]:
            VehicleDocument.objects.create(
                vehicle=self.vehicle,
                document_type=doc_type,
                document_file=SimpleUploadedFile(
                    f"{doc_type}_driver_owned.pdf", b"%PDF-1.4 dummy", content_type="application/pdf"
                ),
                expiry_date=expiry,
                verification_status=VehicleDocument.VerificationStatus.VERIFIED,
                verified_at=now,
                verified_by=self.staff_user,
            )
        synchronize_vehicle_document_status(self.vehicle)
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.verification_status, Vehicle.VerificationStatus.VERIFIED)
        self.assertIsNotNone(self.vehicle.reviewed_at)
