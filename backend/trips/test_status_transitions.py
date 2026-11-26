from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from rest_framework.test import APIClient
from rest_framework import status

from businesses.models import Business
from vehicles.models import Vehicle
from drivers.models import (
    DriverProfile,
    DriverDocument,
    DriverBusiness,
)
from .models import Trip


User = get_user_model()


class TripStatusTransitionTests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            phone_number="+919555555551",
            password="TestPassword123!",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919555555552",
            password="TestPassword123!",
        )

        self.staff_user = User.objects.create_user(
            phone_number="+919555555553",
            password="TestPassword123!",
        )

        self.staff_user.is_staff = True
        self.staff_user.save(update_fields=["is_staff"])

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Status Test Transport",
            phone_number="+919555555554",
        )

        self.other_business = Business.objects.create(
            owner=self.other_owner,
            business_name="Other Status Transport",
            phone_number="+919555555555",
        )

        self.vehicle = Vehicle.objects.create(
            business=self.business,
            vehicle_number="TN50EE1234",
            vehicle_type="LORRY",
            load_capacity_tonnes="16.00",
            permit_type="STATE",
        )

        self.driver = self.create_verified_driver()

        self.client.force_authenticate(
            user=self.owner
        )

    def create_verified_driver(self):
        driver_user = User.objects.create_user(
            phone_number="+919555555556",
            password="TestPassword123!",
        )

        driver = DriverProfile.objects.create(
            user=driver_user,
            full_name="Status Test Driver",
        )

        now = timezone.now()

        document_types = [
            DriverDocument.DocumentType.DRIVING_LICENCE,
            DriverDocument.DocumentType.AADHAAR,
        ]

        for document_type in document_types:
            dummy_file = SimpleUploadedFile(
                f"status_test_{document_type}.pdf",
                b"%PDF-1.4 ManiLoad status test document",
                content_type="application/pdf",
            )

            DriverDocument.objects.create(
                driver=driver,
                document_type=document_type,
                document_file=dummy_file,
                verification_status=(
                    DriverDocument.VerificationStatus.VERIFIED
                ),
                verified_at=now,
                verified_by=self.staff_user,
            )

        DriverBusiness.objects.create(
            business=self.business,
            driver=driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=timezone.localdate(),
            approved_by=self.owner,
            approved_at=now,
        )

        return driver

    def create_trip(
        self,
        status_value=Trip.Status.DRAFT,
        business=None,
        owner=None,
    ):
        business = business or self.business
        owner = owner or business.owner

        assigned_statuses = [
            Trip.Status.ASSIGNED,
            Trip.Status.IN_PROGRESS,
            Trip.Status.COMPLETED,
        ]

        needs_assignment = status_value in assigned_statuses

        return Trip.objects.create(
            business=business,
            vehicle=(
                self.vehicle
                if needs_assignment and business == self.business
                else None
            ),
            driver=(
                self.driver
                if needs_assignment and business == self.business
                else None
            ),
            created_by=owner,
            customer_name="Status Test Customer",
            customer_phone="9876543210",
            pickup_location="Chennai",
            drop_location="Madurai",
            goods_description="Rice bags",
            load_quantity="10.00",
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent="15000.00",
            planned_start_datetime="2026-12-20T08:00:00+05:30",
            planned_end_datetime="2026-12-20T18:00:00+05:30",
            status=status_value,
        )

    def change_status(self, trip, new_status):
        return self.client.post(
            f"/api/trips/{trip.id}/status/",
            {"status": new_status},
            format="json",
        )

    def test_historical_cancelled_trip_can_have_no_cancellation_timestamp(self):
        trip = self.create_trip(
            status_value=Trip.Status.CANCELLED,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.CANCELLED,
        )
        self.assertIsNone(trip.cancelled_at)

    def test_customer_cancellation_can_be_recorded_for_draft_trip(self):
        trip = self.create_trip()

        response = self.change_status(
            trip,
            Trip.Status.CANCELLED,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.CANCELLED,
        )
        self.assertIsNotNone(trip.cancelled_at)

    def test_customer_cancellation_can_be_recorded_for_assigned_trip(self):
        trip = self.create_trip(
            status_value=Trip.Status.ASSIGNED,
        )

        response = self.change_status(
            trip,
            Trip.Status.CANCELLED,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.CANCELLED,
        )
        self.assertIsNotNone(trip.cancelled_at)

    def test_assigned_trip_can_start(self):
        trip = self.create_trip(
            status_value=Trip.Status.ASSIGNED,
        )

        response = self.change_status(
            trip,
            Trip.Status.IN_PROGRESS,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.IN_PROGRESS,
        )
        self.assertIsNone(trip.cancelled_at)

    def test_in_progress_trip_can_be_completed(self):
        trip = self.create_trip(
            status_value=Trip.Status.IN_PROGRESS,
        )

        response = self.change_status(
            trip,
            Trip.Status.COMPLETED,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.COMPLETED,
        )
        self.assertIsNone(trip.cancelled_at)

    def test_in_progress_trip_cannot_be_cancelled(self):
        trip = self.create_trip(
            status_value=Trip.Status.IN_PROGRESS,
        )

        response = self.change_status(
            trip,
            Trip.Status.CANCELLED,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertIn(
            "started",
            str(response.data).lower(),
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.IN_PROGRESS,
        )

    def test_draft_trip_cannot_skip_assignment_and_start(self):
        trip = self.create_trip()

        response = self.change_status(
            trip,
            Trip.Status.IN_PROGRESS,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.DRAFT,
        )

    def test_completed_trip_cannot_change_status(self):
        trip = self.create_trip(
            status_value=Trip.Status.COMPLETED,
        )

        response = self.change_status(
            trip,
            Trip.Status.CANCELLED,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.COMPLETED,
        )

    def test_cancelled_trip_cannot_restart(self):
        trip = self.create_trip(
            status_value=Trip.Status.CANCELLED,
        )

        response = self.change_status(
            trip,
            Trip.Status.ASSIGNED,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.CANCELLED,
        )

    def test_other_owner_cannot_change_trip_status(self):
        trip = self.create_trip(
            business=self.other_business,
            owner=self.other_owner,
        )

        response = self.change_status(
            trip,
            Trip.Status.CANCELLED,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.DRAFT,
        )

    def test_unauthenticated_user_cannot_change_status(self):
        trip = self.create_trip()

        self.client.force_authenticate(user=None)

        response = self.change_status(
            trip,
            Trip.Status.CANCELLED,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.DRAFT,
        )

    def test_invalid_status_value_is_rejected(self):
        trip = self.create_trip()

        response = self.change_status(
            trip,
            "FLYING",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.DRAFT,
        )

    def test_patch_cannot_bypass_status_endpoint(self):
        trip = self.create_trip()

        response = self.client.patch(
            f"/api/trips/{trip.id}/",
            {"status": Trip.Status.IN_PROGRESS},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.status,
            Trip.Status.DRAFT,
        )
