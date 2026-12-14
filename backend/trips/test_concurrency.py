from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import TransactionTestCase
from django.utils import timezone

from rest_framework.test import APIClient

from businesses.models import Business
from vehicles.models import Vehicle, VehicleDocument, VehicleAssignment
from drivers.models import DriverProfile, DriverDocument, DriverBusiness
from .models import Trip


User = get_user_model()


class TripConcurrentAssignmentTests(TransactionTestCase):
    """
    Verify that simultaneous assignments cannot reserve
    the same vehicle or driver for overlapping trips.

    These tests require MySQL/InnoDB row-locking support.
    """

    reset_sequences = True

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919444444441",
            password="TestPassword123!",
        )

        self.staff_user = User.objects.create_user(
            phone_number="+919444444442",
            password="TestPassword123!",
        )

        self.staff_user.is_staff = True
        self.staff_user.save(update_fields=["is_staff"])

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Concurrency Test Transport",
            phone_number="+919444444443",
        )

        self.vehicle_one = self.create_vehicle("TN40DD1111")
        self.vehicle_two = self.create_vehicle("TN40DD2222")

        self.driver_one = self.create_driver(
            "+919444444444",
            "Concurrency Driver One",
        )

        self.driver_two = self.create_driver(
            "+919444444445",
            "Concurrency Driver Two",
        )

    def create_vehicle(self, vehicle_number, business=None):
        business = business or self.business
        now = timezone.now()

        vehicle = Vehicle.objects.create(
            business=business,
            vehicle_number=vehicle_number,
            vehicle_type="LORRY",
            load_capacity_tonnes="16.00",
            permit_type="STATE",
            required_licence_class="TEST_CLASS",
        )

        documents = [
            (VehicleDocument.DocumentType.RC, None),
            (
                VehicleDocument.DocumentType.INSURANCE,
                timezone.localdate() + timedelta(days=365),
            ),
            (
                VehicleDocument.DocumentType.PERMIT,
                timezone.localdate() + timedelta(days=365),
            ),
        ]

        for document_type, expiry_date in documents:
            VehicleDocument.objects.create(
                vehicle=vehicle,
                document_type=document_type,
                document_file=SimpleUploadedFile(
                    f"{vehicle_number}_{document_type}.pdf",
                    b"%PDF-1.4 ManiLoad dummy vehicle document",
                    content_type="application/pdf",
                ),
                expiry_date=expiry_date,
                verification_status=VehicleDocument.VerificationStatus.VERIFIED,
                verified_at=now,
                verified_by=self.staff_user,
            )

        vehicle.verification_status = Vehicle.VerificationStatus.VERIFIED
        vehicle.reviewed_by = self.staff_user
        vehicle.reviewed_at = now
        vehicle.save()
        return vehicle

    def create_driver(self, phone_number, full_name):
        driver_user = User.objects.create_user(
            phone_number=phone_number,
            password="TestPassword123!",
        )

        driver = DriverProfile.objects.create(
            user=driver_user,
            full_name=full_name,
        )

        now = timezone.now()

        document_types = [
            DriverDocument.DocumentType.DRIVING_LICENCE,
            DriverDocument.DocumentType.AADHAAR,
        ]

        for document_type in document_types:
            dummy_file = SimpleUploadedFile(
                f"{phone_number[-4:]}_{document_type}.pdf",
                b"%PDF-1.4 ManiLoad concurrency test document",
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

        DriverBusiness.objects.create(
            business=self.business,
            driver=driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=timezone.localdate(),
            approved_by=self.owner,
            approved_at=now,
        )

        return driver


    def create_trip(self, business=None):
        business = business or self.business

        return Trip.objects.create(
            business=business,
            vehicle=None,
            driver=None,
            created_by=business.owner,
            customer_name="Concurrent Test Customer",
            customer_phone="9876543210",
            pickup_location="Chennai",
            drop_location="Madurai",
            goods_description="Rice bags",
            load_quantity="10.00",
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent="15000.00",
            planned_start_datetime="2026-12-20T08:00:00+05:30",
            planned_end_datetime="2026-12-20T18:00:00+05:30",
            status=Trip.Status.DRAFT,
        )


    def assign_simultaneously(
        self,
        trip_id,
        vehicle_id,
        driver_id,
        barrier,
    ):
        """
        Each worker uses its own database connection
        and its own authenticated API client.
        """

        close_old_connections()

        try:
            client = APIClient()
            client.force_authenticate(user=self.owner)

            barrier.wait(timeout=15)

            response = client.post(
                f"/api/trips/{trip_id}/assign/",
                {
                    "vehicle": str(vehicle_id),
                    "driver": str(driver_id),
                },
                format="json",
            )

            return response.status_code

        finally:
            close_old_connections()

    def run_two_assignments(
        self,
        assignment_one,
        assignment_two,
    ):
        barrier = Barrier(2)

        with ThreadPoolExecutor(max_workers=2) as executor:
            future_one = executor.submit(
                self.assign_simultaneously,
                *assignment_one,
                barrier,
            )

            future_two = executor.submit(
                self.assign_simultaneously,
                *assignment_two,
                barrier,
            )

            return [
                future_one.result(timeout=30),
                future_two.result(timeout=30),
            ]
    def approve_vehicle_for_driver(self, vehicle, driver, business):
        association = DriverBusiness.objects.get(
        business=business,
        driver=driver,
        status=DriverBusiness.AssociationStatus.ACTIVE,
    )

        return VehicleAssignment.objects.create(
            vehicle=vehicle,
            driver_business=association,
            status=VehicleAssignment.Status.ACTIVE,
            requested_by=business.owner,
            approved_by=business.owner,
            approved_at=timezone.now(),
    )

    def assert_only_one_assignment_succeeded(self, results):
        self.assertEqual(
            results.count(200),
            1,
            f"Expected exactly one successful assignment. Results: {results}",
        )

        self.assertEqual(
            results.count(400),
            1,
            f"Expected exactly one rejected assignment. Results: {results}",
        )

    def test_simultaneous_assignments_cannot_use_same_vehicle(self):
        self.approve_vehicle_for_driver(
            self.vehicle_one, self.driver_one, self.business
        )
        self.approve_vehicle_for_driver(
            self.vehicle_one, self.driver_two, self.business
        )

        trip_one = self.create_trip()
        trip_two = self.create_trip()

        results = self.run_two_assignments(
            (
                trip_one.id,
                self.vehicle_one.id,
                self.driver_one.id,
            ),
            (
                trip_two.id,
                self.vehicle_one.id,
                self.driver_two.id,
            ),
        )

        self.assert_only_one_assignment_succeeded(results)

        trip_one.refresh_from_db()
        trip_two.refresh_from_db()

        assigned_trips = [
            trip for trip in [trip_one, trip_two]
            if trip.status == Trip.Status.ASSIGNED
        ]

        self.assertEqual(len(assigned_trips), 1)
    def test_simultaneous_assignments_cannot_use_same_driver(self):
        second_business = Business.objects.create(
            owner=self.owner,
            business_name="Second Concurrency Test Transport",
            phone_number="+919444444446",
        )

        second_vehicle = self.create_vehicle(
            "TN40DD3333",
            business=second_business,
        )

        DriverBusiness.objects.create(
            business=second_business,
            driver=self.driver_one,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=timezone.localdate(),
            approved_by=self.owner,
            approved_at=timezone.now(),
        )

        self.approve_vehicle_for_driver(
            self.vehicle_one, self.driver_one, self.business
        )
        self.approve_vehicle_for_driver(
            second_vehicle, self.driver_one, second_business
        )

        trip_one = self.create_trip(business=self.business)
        trip_two = self.create_trip(business=second_business)

        results = self.run_two_assignments(
            (
                trip_one.id,
                self.vehicle_one.id,
                self.driver_one.id,
            ),
            (
                trip_two.id,
                second_vehicle.id,
                self.driver_one.id,
            ),
        )

        self.assert_only_one_assignment_succeeded(results)

        trip_one.refresh_from_db()
        trip_two.refresh_from_db()

        assigned_trips = [
            trip for trip in [trip_one, trip_two]
            if trip.status == Trip.Status.ASSIGNED
        ]

        self.assertEqual(len(assigned_trips), 1)
