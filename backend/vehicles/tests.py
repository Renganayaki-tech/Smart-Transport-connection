from datetime import timedelta

from django.test import TestCase
from django.contrib.auth import get_user_model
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
from vehicles.models import Vehicle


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
        self.staff_user = User.objects.create_user(
            phone_number="+919555555553",
            password="TestPassword123!",
        )
        self.staff_user.is_staff = True
        self.staff_user.save(update_fields=["is_staff"])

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
            )

        # Associate the verified driver with the business.
        DriverBusiness.objects.create(
            business=self.business,
            driver=self.driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=timezone.localdate(),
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
