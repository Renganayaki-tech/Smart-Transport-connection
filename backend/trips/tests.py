from datetime import timedelta
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from decimal import Decimal

from rest_framework.test import APIRequestFactory, APIClient
from rest_framework import status

from businesses.models import Business
from vehicles.models import Vehicle, VehicleDocument, VehicleAssignment
from drivers.models import (
    DriverProfile,
    DriverDocument,
    DriverBusiness,
)
from expenses.models import Expense
from financials.models import (
    Commission,
    DriverPayment,
    DriverPaymentTransaction,
    FinancialAuditLog,
)

from .models import Trip
from .serializers import TripSerializer

from django.core.exceptions import ValidationError
from .services import assign_trip

User = get_user_model()


class TripSerializerTests(TestCase):

    def setUp(self):
        self.factory = APIRequestFactory()

        self.owner = User.objects.create_user(
            phone_number="+919111111111",
            password="TestPassword123!"
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Test Transport",
            phone_number="+919111111112"
        )

        self.vehicle = Vehicle.objects.create(
            business=self.business,
            vehicle_number="TN10AA1234",
            vehicle_type="LORRY",
            load_capacity_tonnes="16.00",
            permit_type="STATE"
        )

        self.driver_user = User.objects.create_user(
            phone_number="+919111111114",
            password="TestPassword123!"
        )

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Test Driver"
        )

        request = self.factory.post("/api/trips/")
        request.user = self.owner

        self.context = {
            "request": request
        }

        self.valid_data = {
            "business": str(self.business.id),
            "customer_name": "Test Customer",
            "customer_phone": "9876543210",
            "pickup_location": "Chennai",
            "drop_location": "Madurai",
            "goods_description": "Rice bags",
            "load_quantity": "10.00",
            "quantity_unit": "TONNES",
            "agreed_rent": "15000.00",
            "planned_start_datetime": "2026-12-01T08:00:00+05:30",
            "planned_end_datetime": "2026-12-01T18:00:00+05:30",
            "notes": "Serializer test"
        }

    def test_valid_draft_trip(self):
        serializer = TripSerializer(
            data=self.valid_data,
            context=self.context
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors
        )

        self.assertEqual(
            serializer.validated_data["business"],
            self.business
        )

        self.assertNotIn("vehicle", serializer.validated_data)
        self.assertNotIn("driver", serializer.validated_data)

    def test_direct_vehicle_assignment_is_rejected(self):
        data = self.valid_data.copy()
        data["vehicle"] = str(self.vehicle.id)

        serializer = TripSerializer(
            data=data,
            context=self.context
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("vehicle", serializer.errors)

    def test_direct_driver_assignment_is_rejected(self):
        data = self.valid_data.copy()
        data["driver"] = str(self.driver.id)

        serializer = TripSerializer(
            data=data,
            context=self.context
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("driver", serializer.errors)

    def test_negative_rent_is_rejected(self):
        data = self.valid_data.copy()
        data["agreed_rent"] = "-100.00"

        serializer = TripSerializer(
            data=data,
            context=self.context
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("agreed_rent", serializer.errors)

    def test_zero_quantity_is_rejected(self):
        data = self.valid_data.copy()
        data["load_quantity"] = "0.00"

        serializer = TripSerializer(
            data=data,
            context=self.context
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("load_quantity", serializer.errors)

    def test_end_before_start_is_rejected(self):
        data = self.valid_data.copy()
        data["planned_end_datetime"] = (
            "2026-12-01T07:00:00+05:30"
        )

        serializer = TripSerializer(
            data=data,
            context=self.context
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("planned_end_datetime", serializer.errors)


class TripAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            phone_number="+919222222221",
            password="TestPassword123!"
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919222222222",
            password="TestPassword123!"
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="API Test Transport",
            phone_number="+919222222223"
        )

        self.other_business = Business.objects.create(
            owner=self.other_owner,
            business_name="Other Owner Transport",
            phone_number="+919222222224"
        )

        self.vehicle = Vehicle.objects.create(
            business=self.business,
            vehicle_number="TN20BB1234",
            vehicle_type="LORRY",
            load_capacity_tonnes="15.00",
            permit_type="STATE"
        )

        self.driver_user = User.objects.create_user(
            phone_number="+919222222225",
            password="TestPassword123!"
        )

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="API Test Driver"
        )

        self.valid_data = {
            "business": str(self.business.id),
            "customer_name": "API Test Customer",
            "customer_phone": "9876543210",
            "pickup_location": "Chennai",
            "drop_location": "Coimbatore",
            "goods_description": "Cement bags",
            "load_quantity": "12.00",
            "quantity_unit": "TONNES",
            "agreed_rent": "18000.00",
            "planned_start_datetime": "2026-12-05T08:00:00+05:30",
            "planned_end_datetime": "2026-12-05T18:00:00+05:30",
            "notes": "API integration test"
        }

        self.client.force_authenticate(user=self.owner)

    def test_direct_vehicle_and_driver_assignment_is_rejected(self):
        data = self.valid_data.copy()
        data["vehicle"] = str(self.vehicle.id)
        data["driver"] = str(self.driver.id)

        response = self.client.post(
            "/api/trips/",
            data,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertIn("vehicle", response.data)
        self.assertIn("driver", response.data)

        self.assertFalse(
            Trip.objects.filter(
                business=self.business,
                created_by=self.owner
            ).exists()
        )

    def create_trip(
        self,
        owner=None,
        business=None,
        status_value=Trip.Status.DRAFT
    ):
        owner = owner or self.owner
        business = business or self.business

        return Trip.objects.create(
            business=business,
            vehicle=None,
            driver=None,
            created_by=owner,
            customer_name="Existing Test Customer",
            customer_phone="9876543210",
            pickup_location="Chennai",
            drop_location="Salem",
            goods_description="Steel",
            load_quantity="5.00",
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent="10000.00",
            planned_start_datetime="2026-12-10T08:00:00+05:30",
            planned_end_datetime="2026-12-10T18:00:00+05:30",
            status=status_value
        )

    def test_trip_response_includes_total_approved_expenses(self):
        trip = self.create_trip()

        # Approved expense: should be included.
        Expense.objects.create(
            business=self.business,
            trip=trip,
            category=Expense.Category.FUEL,
            amount="1000.00",
            expense_date=timezone.localdate(),
            description="Diesel expense",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.OWNER,
            submitted_by=self.owner,
            status=Expense.Status.APPROVED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

        # Pending expense: should be excluded.
        Expense.objects.create(
            business=self.business,
            trip=trip,
            category=Expense.Category.TOLL,
            amount="300.00",
            expense_date=timezone.localdate(),
            description="Pending toll expense",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.OWNER,
            submitted_by=self.owner,
            status=Expense.Status.PENDING,
        )

        # Rejected expense: should be excluded.
        Expense.objects.create(
            business=self.business,
            trip=trip,
            category=Expense.Category.FOOD,
            amount="200.00",
            expense_date=timezone.localdate(),
            description="Rejected food expense",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.OWNER,
            submitted_by=self.owner,
            status=Expense.Status.REJECTED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
            rejection_reason="Invalid expense.",
        )

        response = self.client.get(f"/api/trips/{trip.id}/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data["total_trip_expense"],
            Decimal("1000.00")
        )

    def test_trip_without_expenses_returns_zero(self):
        trip = self.create_trip()

        response = self.client.get(f"/api/trips/{trip.id}/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data["total_trip_expense"],
            Decimal("0.00")
        )

    def test_total_trip_expense_cannot_be_set_through_api(self):
        data = self.valid_data.copy()
        data["total_trip_expense"] = "9999.00"

        response = self.client.post(
            "/api/trips/",
            data,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.assertEqual(
            response.data["total_trip_expense"],
            Decimal("0.00")
        )

    def test_authenticated_owner_can_create_trip(self):
        response = self.client.post(
            "/api/trips/",
            self.valid_data,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.assertTrue(
            Trip.objects.filter(
                business=self.business,
                created_by=self.owner
            ).exists()
        )

    def test_unauthenticated_user_cannot_create_trip(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            "/api/trips/",
            self.valid_data,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

    def test_owner_can_list_only_own_trips(self):
        own_trip = self.create_trip()

        self.create_trip(
            owner=self.other_owner,
            business=self.other_business
        )

        response = self.client.get("/api/trips/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        returned_ids = [
            item["id"] for item in response.data
        ]

        self.assertEqual(
            returned_ids,
            [str(own_trip.id)]
        )

    def test_owner_can_retrieve_own_trip(self):
        trip = self.create_trip()

        response = self.client.get(f"/api/trips/{trip.id}/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data["id"],
            str(trip.id)
        )

    def test_owner_cannot_retrieve_another_owners_trip(self):
        trip = self.create_trip(
            owner=self.other_owner,
            business=self.other_business
        )

        response = self.client.get(f"/api/trips/{trip.id}/")

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

    def test_owner_can_update_draft_trip(self):
        trip = self.create_trip()

        response = self.client.patch(
            f"/api/trips/{trip.id}/",
            {"customer_name": "Updated Customer"},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.customer_name,
            "Updated Customer"
        )

    def test_non_draft_trip_cannot_be_updated(self):
        trip = self.create_trip(
            status_value=Trip.Status.COMPLETED
        )

        response = self.client.patch(
            f"/api/trips/{trip.id}/",
            {"customer_name": "Changed Customer"},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        trip.refresh_from_db()

        self.assertEqual(
            trip.customer_name,
            "Existing Test Customer"
        )

    def test_owner_cannot_create_trip_for_another_owners_business(self):
        data = self.valid_data.copy()
        data["business"] = str(self.other_business.id)

        response = self.client.post(
            "/api/trips/",
            data,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertIn("business", response.data)


class TripAssignmentAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            phone_number="+919333333331",
            password="TestPassword123!"
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919333333332",
            password="TestPassword123!"
        )

        self.staff_user = User.objects.create_superuser(
        phone_number="+919333333333",
        password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Assignment Test Transport",
            phone_number="+919333333334"
        )

        self.other_business = Business.objects.create(
            owner=self.other_owner,
            business_name="Other Assignment Transport",
            phone_number="+919333333335"
        )

        self.vehicle = self.create_vehicle(
            self.business,
            "TN30CC1234"
        )

        self.driver = self.create_driver(
            "+919333333336",
            "Assignment Test Driver",
            verified=True,
            associated=True
        )

        self.client.force_authenticate(user=self.owner)

    def create_vehicle(self, business, vehicle_number):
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
            (
                VehicleDocument.DocumentType.RC,
                None,
            ),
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

    def create_driver(
        self,
        phone_number,
        full_name,
        verified=True,
        associated=True
    ):
        driver_user = User.objects.create_user(
            phone_number=phone_number,
            password="TestPassword123!"
        )

        driver = DriverProfile.objects.create(
            user=driver_user,
            full_name=full_name
        )

        if verified:
            now = timezone.now()

            document_types = [
                DriverDocument.DocumentType.DRIVING_LICENCE,
                DriverDocument.DocumentType.AADHAAR,
            ]

            for document_type in document_types:
                dummy_file = SimpleUploadedFile(
                    f"{phone_number[-4:]}_{document_type}.pdf",
                    b"%PDF-1.4 ManiLoad dummy test document",
                    content_type="application/pdf"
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

        if associated:
            DriverBusiness.objects.create(
                business=self.business,
                driver=driver,
                status=DriverBusiness.AssociationStatus.ACTIVE,
                join_date=timezone.localdate(),
                approved_by=self.owner,
                approved_at=timezone.now()
            )

        return driver


    def create_trip(
        self,
        business=None,
        owner=None,
        status_value=Trip.Status.DRAFT,
        vehicle=None,
        driver=None,
    ):
        business = business or self.business
        owner = owner or business.owner

        # A trip with a driver and vehicle needs an active approval
        # for this exact driver, vehicle and business.
        vehicle_assignment = None

        if vehicle is not None and driver is not None and vehicle.is_active:
            association = DriverBusiness.objects.filter(
                business=business,
                driver=driver,
                status=DriverBusiness.AssociationStatus.ACTIVE,
            ).first()

            if association is not None:
                vehicle_assignment = VehicleAssignment.objects.filter(
                    driver_business=association,
                    vehicle=vehicle,
                    status=VehicleAssignment.Status.ACTIVE,
                ).first()

                if vehicle_assignment is None:
                    existing_assignment = VehicleAssignment.objects.filter(
                        driver_business=association,
                        status=VehicleAssignment.Status.ACTIVE,
                    ).first()

                    if existing_assignment:
                        existing_assignment.status = VehicleAssignment.Status.ENDED
                        existing_assignment.ended_at = timezone.now()
                        existing_assignment.save()

                    vehicle_assignment = VehicleAssignment.objects.create(
                        vehicle=vehicle,
                        driver_business=association,
                        status=VehicleAssignment.Status.ACTIVE,
                        requested_by=owner,
                        approved_by=owner,
                        approved_at=timezone.now(),
                    )

        return Trip.objects.create(
            business=business,
            vehicle=vehicle,
            driver=driver,
            vehicle_assignment=vehicle_assignment,
            created_by=owner,
            customer_name="Assignment Test Customer",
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


    def test_business_owned_vehicle_does_not_need_separate_vehicle_assignment(self):
        trip = self.create_trip()
        association = DriverBusiness.objects.get(
            business=self.business,
            driver=self.driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
        )
        VehicleAssignment.objects.filter(
            vehicle=self.vehicle, driver_business=association
        ).delete()

        response = self.assign(trip)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        trip.refresh_from_db()
        self.assertEqual(trip.vehicle, self.vehicle)
        self.assertEqual(trip.driver, self.driver)

    def assign(
        self,
        trip,
        vehicle=None,
        driver=None,
        commissions=None,
        driver_payment_data=None,
    ):
        data = {
            "vehicle": str((vehicle or self.vehicle).id),
            "driver": str((driver or self.driver).id),
        }

        if commissions is not None:
            data["commissions"] = commissions

        if driver_payment_data is not None:
            data["driver_payment_data"] = driver_payment_data
        selected_vehicle = vehicle or self.vehicle
        selected_driver = driver or self.driver

        association = DriverBusiness.objects.filter(
            business=trip.business,
            driver=selected_driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
        ).first()

        if association is not None and selected_vehicle.is_active:
            existing_assignment = VehicleAssignment.objects.filter(
                driver_business=association,
                status=VehicleAssignment.Status.ACTIVE,
            ).first()

            if existing_assignment and existing_assignment.vehicle_id != selected_vehicle.id:
                existing_assignment.status = VehicleAssignment.Status.ENDED
                existing_assignment.ended_at = timezone.now()
                existing_assignment.save()

            if not VehicleAssignment.objects.filter(
                driver_business=association,
                vehicle=selected_vehicle,
                status=VehicleAssignment.Status.ACTIVE,
            ).exists():
                VehicleAssignment.objects.create(
                    vehicle=selected_vehicle,
                    driver_business=association,
                    status=VehicleAssignment.Status.ACTIVE,
                    requested_by=trip.business.owner,
                    approved_by=trip.business.owner,
                    approved_at=timezone.now(),
                )

        response = self.client.post(
            f"/api/trips/{trip.id}/assign/",
            data,
            format="json",
        )
        return response
    
    def test_assignment_without_driver_payment_creates_no_arrangement(self):
        trip = self.create_trip()

        response = self.assign(trip)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertFalse(
            DriverPayment.objects.filter(trip=trip).exists()
        )
        self.assertFalse(
            FinancialAuditLog.objects.filter(
                trip=trip,
                action=FinancialAuditLog.Action.COMMISSION_CREATED,
            ).exists()
        )


    def test_initial_assignment_creates_driver_payment(self):
        trip = self.create_trip()

        response = self.assign(
            trip,
            driver_payment_data={
                "agreed_amount": "12000.00"
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        arrangement = DriverPayment.objects.get(trip=trip)

        self.assertEqual(arrangement.driver, self.driver)
        self.assertEqual(arrangement.business, self.business)
        self.assertEqual(arrangement.agreed_amount, Decimal("12000.00"))
        self.assertEqual(arrangement.version, 1)
        self.assertEqual(arrangement.status, DriverPayment.Status.ACTIVE)
        audit = FinancialAuditLog.objects.get(
            trip=trip,
            action=(
                FinancialAuditLog.Action
                .DRIVER_PAYMENT_ARRANGEMENT_CREATED
            ),
            target_type=(
                FinancialAuditLog.TargetType
                .DRIVER_PAYMENT_ARRANGEMENT
            ),
            target_id=arrangement.id,
        )

        self.assertEqual(
            audit.after_data["status"],
            DriverPayment.Status.ACTIVE,
        )
        self.assertEqual(
            audit.after_data["driver_id"],
            str(self.driver.id),
        )
        self.assertEqual(audit.after_data["version"], 1)
        self.assertEqual(
            audit.after_data["agreed_amount"],
            "12000.00",
        )


    def test_reassignment_supersedes_old_arrangement_and_creates_new_version(self):
        trip = self.create_trip()

        first_response = self.assign(
            trip,
            driver_payment_data={
                "agreed_amount": "12000.00"
            },
        )

        self.assertEqual(first_response.status_code, status.HTTP_200_OK)

        old_arrangement = DriverPayment.objects.get(trip=trip)

        second_driver = self.create_driver(
            "+919333333341",
            "Replacement Driver",
            verified=True,
            associated=True,
        )

        second_vehicle = self.create_vehicle(
            self.business,
            "TN30CC7777",
        )

        response = self.assign(
            trip,
            vehicle=second_vehicle,
            driver=second_driver,
            driver_payment_data={
                "agreed_amount": "14000.00"
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        trip.refresh_from_db()
        old_arrangement.refresh_from_db()

        new_arrangement = DriverPayment.objects.get(
            trip=trip,
            version=2,
        )

        self.assertEqual(trip.driver, second_driver)

        self.assertEqual(
            old_arrangement.status,
            DriverPayment.Status.SUPERSEDED,
        )

        self.assertEqual(
            new_arrangement.status,
            DriverPayment.Status.ACTIVE,
        )

        self.assertEqual(new_arrangement.driver, second_driver)
        self.assertEqual(new_arrangement.agreed_amount, Decimal("14000.00"))
        
            # Old arrangement must retain its original driver and amount.
        self.assertEqual(old_arrangement.driver, self.driver)
        self.assertEqual(
        old_arrangement.agreed_amount,
        Decimal("12000.00"),
    )

    # Both historical and current arrangements must remain.
        self.assertEqual(
        DriverPayment.objects.filter(trip=trip).count(),
        2,
    )

    # Only one active arrangement should exist.
        self.assertEqual(
        DriverPayment.objects.filter(
            trip=trip,
            status=DriverPayment.Status.ACTIVE,
        ).count(),
        1,
    )
        creation_audit = FinancialAuditLog.objects.get(
            trip=trip,
            action=(
                FinancialAuditLog.Action
                .DRIVER_PAYMENT_ARRANGEMENT_CREATED
            ),
            target_id=new_arrangement.id,
        )

        supersession_audit = FinancialAuditLog.objects.get(
            trip=trip,
            action=(
                FinancialAuditLog.Action
                .DRIVER_PAYMENT_ARRANGEMENT_SUPERSEDED
            ),
            target_id=old_arrangement.id,
        )

        self.assertEqual(
            creation_audit.after_data["driver_id"],
            str(second_driver.id),
        )

        self.assertEqual(
            supersession_audit.before_data["status"],
            DriverPayment.Status.ACTIVE,
        )

        self.assertEqual(
            supersession_audit.after_data["status"],
            DriverPayment.Status.SUPERSEDED,
        )

        self.assertEqual(
            supersession_audit.before_data["driver_id"],
            str(self.driver.id),
        )


    def test_reassignment_is_rejected_after_driver_payment(self):
        trip = self.create_trip()

        response = self.assign(
            trip,
            driver_payment_data={
                "agreed_amount": "12000.00"
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        arrangement = DriverPayment.objects.get(trip=trip)

        DriverPaymentTransaction.objects.create(
            driver_payment=arrangement,
            amount=Decimal("3000.00"),
            payment_date=timezone.localdate(),
            payment_method="CASH",
            recorded_by=self.owner,
        )

        second_driver = self.create_driver(
            "+919333333342",
            "Replacement Driver With Payment",
            verified=True,
            associated=True,
        )

        second_vehicle = self.create_vehicle(
            self.business,
            "TN30CC8888",
        )

        response = self.assign(
            trip,
            vehicle=second_vehicle,
            driver=second_driver,
            driver_payment_data={
                "agreed_amount": "14000.00"
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        trip.refresh_from_db()
        arrangement.refresh_from_db()

        self.assertEqual(trip.driver, self.driver)
        self.assertEqual(trip.vehicle, self.vehicle)

        self.assertEqual(
            arrangement.status,
            DriverPayment.Status.ACTIVE,
        )
        # Existing payment history must remain untouched.
        self.assertEqual(
            DriverPaymentTransaction.objects.filter(
                driver_payment=arrangement
            ).count(),
            1,
        )
        self.assertEqual(
            DriverPayment.objects.filter(trip=trip).count(),
            1,
        )


    def test_same_driver_compensation_cannot_be_overwritten(self):
        trip = self.create_trip()

        response = self.assign(
            trip,
            driver_payment_data={
                "agreed_amount": "12000.00"
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.assign(
            trip,
            driver_payment_data={
                "agreed_amount": "15000.00"
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        arrangement = DriverPayment.objects.get(trip=trip)

        self.assertEqual(
            arrangement.agreed_amount,
            Decimal("12000.00"),
        )

        self.assertEqual(
            DriverPayment.objects.filter(trip=trip).count(),
            1,
        )


    def test_invalid_new_compensation_rolls_back_reassignment(self):
        trip = self.create_trip()

        response = self.assign(
            trip,
            driver_payment_data={
                "agreed_amount": "12000.00"
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        old_arrangement = DriverPayment.objects.get(trip=trip)

        second_driver = self.create_driver(
            "+919333333343",
            "Invalid Compensation Replacement",
            verified=True,
            associated=True,
        )

        second_vehicle = self.create_vehicle(
            self.business,
            "TN30CC9998",
        )

        # Call the service directly to test its own validation
        # and transaction rollback, bypassing serializer validation.
        with self.assertRaises(ValidationError):
            assign_trip(
                owner=self.owner,
                trip_id=trip.id,
                vehicle_id=second_vehicle.id,
                driver_id=second_driver.id,
                driver_payment_data={
                    "agreed_amount": Decimal("0.00")
                },
            )

        trip.refresh_from_db()
        old_arrangement.refresh_from_db()

        self.assertEqual(trip.driver, self.driver)
        self.assertEqual(trip.vehicle, self.vehicle)

        self.assertEqual(
            old_arrangement.status,
            DriverPayment.Status.ACTIVE,
        )

        self.assertEqual(
            DriverPayment.objects.filter(trip=trip).count(),
            1,
        )

        def test_owner_can_assign_vehicle_and_driver(self):
            trip = self.create_trip()

            response = self.assign(trip)

            self.assertEqual(
                response.status_code,
                status.HTTP_200_OK
            )

            trip.refresh_from_db()

            self.assertEqual(
                trip.status,
                Trip.Status.ASSIGNED
            )
            self.assertEqual(trip.vehicle, self.vehicle)
            self.assertEqual(trip.driver, self.driver)

    def test_owner_can_reassign_assigned_trip(self):
        trip = self.create_trip()

        first_response = self.assign(trip)

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK
        )

        second_vehicle = self.create_vehicle(
            self.business,
            "TN30CC5678"
        )

        second_driver = self.create_driver(
            "+919333333337",
            "Second Assignment Driver",
            verified=True,
            associated=True
        )

        response = self.assign(
            trip,
            vehicle=second_vehicle,
            driver=second_driver
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        trip.refresh_from_db()

        self.assertEqual(trip.vehicle, second_vehicle)
        self.assertEqual(trip.driver, second_driver)
        self.assertEqual(trip.status, Trip.Status.ASSIGNED)

    def test_vehicle_overlap_is_rejected(self):
        existing_trip = self.create_trip(
            status_value=Trip.Status.ASSIGNED,
            vehicle=self.vehicle,
            driver=self.driver
        )

        target_trip = self.create_trip()

        another_driver = self.create_driver(
            "+919333333338",
            "Another Vehicle Conflict Driver",
            verified=True,
            associated=True
        )

        response = self.assign(
            target_trip,
            vehicle=self.vehicle,
            driver=another_driver
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        target_trip.refresh_from_db()

        self.assertEqual(target_trip.status, Trip.Status.DRAFT)
        self.assertIsNone(target_trip.vehicle)

    def test_driver_overlap_is_rejected(self):
        existing_trip = self.create_trip(
            status_value=Trip.Status.ASSIGNED,
            vehicle=self.vehicle,
            driver=self.driver
        )

        another_vehicle = self.create_vehicle(
            self.business,
            "TN30CC9999"
        )

        target_trip = self.create_trip()

        response = self.assign(
            target_trip,
            vehicle=another_vehicle,
            driver=self.driver
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        target_trip.refresh_from_db()

        self.assertEqual(target_trip.status, Trip.Status.DRAFT)
        self.assertIsNone(target_trip.driver)

    def test_driver_without_verified_documents_is_rejected(self):
        unverified_driver = self.create_driver(
            "+919333333339",
            "Unverified Assignment Driver",
            verified=False,
            associated=False
        )

        response = self.assign(
            self.create_trip(),
            driver=unverified_driver
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertIn(
            "registration",
            str(response.data).lower()
        )

    def test_driver_without_active_business_association_is_rejected(self):
        unassociated_driver = self.create_driver(
            "+919333333340",
            "Unassociated Assignment Driver",
            verified=True,
            associated=False
        )

        response = self.assign(
            self.create_trip(),
            driver=unassociated_driver
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertIn(
            "association",
            str(response.data).lower()
        )

    def test_inactive_vehicle_is_rejected(self):
        self.vehicle.is_active = False
        self.vehicle.save()

        response = self.assign(self.create_trip())

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertIn(
            "inactive",
            str(response.data).lower()
        )

    def test_owner_cannot_assign_another_owners_trip(self):
        other_trip = self.create_trip(
            business=self.other_business,
            owner=self.other_owner
        )

        response = self.assign(other_trip)

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        other_trip.refresh_from_db()

        self.assertEqual(other_trip.status, Trip.Status.DRAFT)

    def test_unauthenticated_user_cannot_assign_trip(self):
        trip = self.create_trip()

        self.client.force_authenticate(user=None)

        response = self.assign(trip)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

    def test_missing_assignment_ids_are_rejected(self):
        trip = self.create_trip()

        response = self.client.post(
            f"/api/trips/{trip.id}/assign/",
            {},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_initial_assignment_creates_percentage_commission(self):
        trip = self.create_trip()

        response = self.assign(
            trip,
            commissions=[
                {
                    "commission_type": "BROKER",
                    "calculation_method": "PERCENTAGE",
                    "percentage_rate": "5.00",
                    "payer_type": "BUSINESS",
                    "recipient_type": "BROKER",
                    "recipient_name": "ABC Broker",
                }
            ],
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        commission = Commission.objects.get(
            trip=trip,
            commission_type="BROKER",
        )

        self.assertEqual(
            commission.calculation_base,
            Decimal("15000.00")
        )
        self.assertEqual(
            commission.percentage_rate,
            Decimal("5.00")
        )
        self.assertEqual(
            commission.calculated_amount,
            Decimal("750.00")
        )
        self.assertEqual(
            commission.status,
            Commission.Status.PENDING
        )
        audit = FinancialAuditLog.objects.get(
            trip=trip,
            action=FinancialAuditLog.Action.COMMISSION_CREATED,
            target_type=FinancialAuditLog.TargetType.COMMISSION,
            target_id=commission.id,
        )

        self.assertEqual(
            audit.after_data["commission_type"],
            Commission.CommissionType.BROKER,
        )
        self.assertEqual(
            audit.after_data["calculation_base"],
            "15000.00",
        )
        self.assertEqual(
            audit.after_data["calculated_amount"],
            "750.00",
        )
        self.assertEqual(
            audit.after_data["recipient_name"],
            "ABC Broker",
        )
    def test_initial_assignment_creates_fixed_commission(self):
        trip = self.create_trip()

        response = self.assign(
            trip,
            commissions=[
                {
                    "commission_type": "PLATFORM",
                    "calculation_method": "FIXED",
                    "fixed_amount": "500.00",
                    "payer_type": "BUSINESS",
                    "recipient_type": "PLATFORM",
                }
            ],
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        commission = Commission.objects.get(
            trip=trip,
            commission_type="PLATFORM",
        )

        self.assertEqual(
            commission.calculation_base,
            Decimal("15000.00")
        )
        self.assertEqual(
            commission.fixed_amount,
            Decimal("500.00")
        )
        self.assertEqual(
            commission.calculated_amount,
            Decimal("500.00")
        )

    def test_reassignment_preserves_original_commission(self):
        trip = self.create_trip()

        first_response = self.assign(
            trip,
            commissions=[
                {
                    "commission_type": "BROKER",
                    "calculation_method": "PERCENTAGE",
                    "percentage_rate": "5.00",
                    "payer_type": "BUSINESS",
                    "recipient_type": "BROKER",
                    "recipient_name": "Original Broker",
                }
            ],
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK
        )

        original_commission = Commission.objects.get(
            trip=trip,
            commission_type="BROKER",
        )

        second_vehicle = self.create_vehicle(
            self.business,
            "TN30CC5678",
        )

        second_driver = self.create_driver(
            "+919333333337",
            "Second Assignment Driver",
            verified=True,
            associated=True,
        )

        second_response = self.assign(
            trip,
            vehicle=second_vehicle,
            driver=second_driver,
            commissions=[
                {
                    "commission_type": "BROKER",
                    "calculation_method": "PERCENTAGE",
                    "percentage_rate": "8.00",
                    "payer_type": "BUSINESS",
                    "recipient_type": "BROKER",
                    "recipient_name": "Changed Broker",
                }
            ],
        )

        self.assertEqual(
            second_response.status_code,
            status.HTTP_200_OK
        )

        original_commission.refresh_from_db()

        self.assertEqual(
            original_commission.percentage_rate,
            Decimal("5.00")
        )
        self.assertEqual(
            original_commission.calculated_amount,
            Decimal("750.00")
        )
        self.assertEqual(
            original_commission.recipient_name,
            "Original Broker"
        )

        self.assertEqual(
            Commission.objects.filter(trip=trip).count(),
            1
        )

    def test_invalid_commission_rolls_back_assignment(self):
        trip = self.create_trip()

        response = self.assign(
            trip,
            commissions=[
                {
                    "commission_type": "BROKER",
                    "calculation_method": "FIXED",
                    "fixed_amount": "20000.00",
                    "payer_type": "BUSINESS",
                    "recipient_type": "BROKER",
                    "recipient_name": "ABC Broker",
                }
            ],
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        trip.refresh_from_db()

        self.assertEqual(trip.status, Trip.Status.DRAFT)
        self.assertIsNone(trip.vehicle_id)
        self.assertIsNone(trip.driver_id)

        self.assertFalse(
            Commission.objects.filter(trip=trip).exists()
        )
        
        
    def change_trip_status(self, trip, new_status):
        return self.client.post(
            f"/api/trips/{trip.id}/status/",
            {"status": new_status},
            format="json",
        )

    def create_pending_broker_commission(self, trip):
        return Commission.objects.create(
            trip=trip,
            business=trip.business,
            commission_type=Commission.CommissionType.BROKER,
            calculation_method=Commission.CalculationMethod.PERCENTAGE,
            percentage_rate=Decimal("5.00"),
            fixed_amount=None,
            calculation_base=Decimal("15000.00"),
            calculated_amount=Decimal("750.00"),
            payer_type=Commission.PayerType.BUSINESS,
            recipient_type=Commission.RecipientType.BROKER,
            recipient_name="ABC Broker",
            status=Commission.Status.PENDING,
            created_by=self.owner,
        )

    def test_completing_trip_earns_pending_broker_commission(self):
        trip = self.create_trip(
            status_value=Trip.Status.IN_PROGRESS,
            vehicle=self.vehicle,
            driver=self.driver,
        )
        commission = self.create_pending_broker_commission(trip)

        response = self.change_trip_status(
            trip,
            Trip.Status.COMPLETED,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        commission.refresh_from_db()
        trip.refresh_from_db()

        self.assertEqual(trip.status, Trip.Status.COMPLETED)
        self.assertEqual(commission.status, Commission.Status.EARNED)
        self.assertIsNotNone(commission.earned_at)
        audit = FinancialAuditLog.objects.get(
            trip=trip,
            action=FinancialAuditLog.Action.COMMISSION_EARNED,
            target_type=FinancialAuditLog.TargetType.COMMISSION,
            target_id=commission.id,
        )

        self.assertEqual(
            audit.before_data["status"],
            Commission.Status.PENDING,
        )
        self.assertEqual(
            audit.after_data["status"],
            Commission.Status.EARNED,
        )

    def test_cancelling_assigned_trip_cancels_pending_commission(self):
        trip = self.create_trip(
            status_value=Trip.Status.ASSIGNED,
            vehicle=self.vehicle,
            driver=self.driver,
        )
        commission = self.create_pending_broker_commission(trip)

        response = self.change_trip_status(
            trip,
            Trip.Status.CANCELLED,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        commission.refresh_from_db()
        trip.refresh_from_db()

        self.assertEqual(trip.status, Trip.Status.CANCELLED)
        self.assertEqual(commission.status, Commission.Status.CANCELLED)
        self.assertIsNone(commission.earned_at)
        audit = FinancialAuditLog.objects.get(
            trip=trip,
            action=FinancialAuditLog.Action.COMMISSION_CANCELLED,
            target_type=FinancialAuditLog.TargetType.COMMISSION,
            target_id=commission.id,
        )

        self.assertEqual(
            audit.before_data["status"],
            Commission.Status.PENDING,
        )
        self.assertEqual(
            audit.after_data["status"],
            Commission.Status.CANCELLED,
        )

    def test_completed_trip_does_not_earn_cancelled_commission(self):
        trip = self.create_trip(
            status_value=Trip.Status.IN_PROGRESS,
            vehicle=self.vehicle,
            driver=self.driver,
        )
        commission = self.create_pending_broker_commission(trip)

        commission.status = Commission.Status.CANCELLED
        commission.save(update_fields=["status"])

        response = self.change_trip_status(
            trip,
            Trip.Status.COMPLETED,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        commission.refresh_from_db()

        self.assertEqual(commission.status, Commission.Status.CANCELLED)
        self.assertIsNone(commission.earned_at)

    def test_invalid_transition_does_not_change_commission(self):
        trip = self.create_trip(
            status_value=Trip.Status.DRAFT,
        )
        commission = self.create_pending_broker_commission(trip)

        response = self.change_trip_status(
            trip,
            Trip.Status.COMPLETED,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        trip.refresh_from_db()
        commission.refresh_from_db()

        self.assertEqual(trip.status, Trip.Status.DRAFT)
        self.assertEqual(commission.status, Commission.Status.PENDING)
        self.assertIsNone(commission.earned_at)
