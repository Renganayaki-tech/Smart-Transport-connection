from datetime import timedelta
from decimal import Decimal

from rest_framework.test import APIClient
from django.core.files.uploadedfile import SimpleUploadedFile

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from businesses.models import Business
from trips.models import Trip

from unittest.mock import patch

from expenses.services import (
    create_owner_expense,
    submit_driver_expense,
    approve_driver_expense,
    reject_driver_expense,
    get_expense_for_receipt_download,
    get_total_approved_trip_expenses,
)


from drivers.models import (
    DriverProfile,
    DriverDocument,
    DriverBusiness,
)

from .models import Expense, ExpenseReimbursement, ExpenseAuditLog

from types import SimpleNamespace

from expenses.serializers import (
    OwnerExpenseCreateSerializer,
    DriverExpenseCreateSerializer,
)

from django.db.models import Sum

class ExpenseModelTests(TestCase):

    def setUp(self):
        # Create two users.
        self.owner = User.objects.create_user(
            phone_number="+919000001001",
            password="TestPassword123!",
        )

        self.other_user = User.objects.create_user(
            phone_number="+919000001002",
            password="TestPassword123!",
        )

        # Create two businesses.
        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Mani Transport",
            phone_number="9876543210",
        )

        self.other_business = Business.objects.create(
            owner=self.other_user,
            business_name="Other Transport",
            phone_number="9876543211",
        )

        # Create a valid draft trip.
        start = timezone.now() + timedelta(hours=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="Test Customer",
            pickup_location="Chennai",
            drop_location="Madurai",
            goods_description="Rice bags",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("15000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=5),
        )

    def create_expense(self, **overrides):
        data = {
            "business": self.business,
            "trip": self.trip,
            "category": Expense.Category.FUEL,
            "amount": Decimal("2500.00"),
            "expense_date": timezone.localdate(),
            "description": "Diesel expense",
            "payment_method": Expense.PaymentMethod.UPI,
            "paid_by": Expense.PaidBy.OWNER,
            "submitted_by": self.owner,
        }

        data.update(overrides)

        return Expense.objects.create(**data)

    def create_approved_driver_expense(self):
        expense = self.create_expense(
            paid_by=Expense.PaidBy.DRIVER,
            status=Expense.Status.APPROVED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )
        return expense

    def test_valid_expense_can_be_created(self):
        expense = self.create_expense()

        self.assertEqual(expense.amount, Decimal("2500.00"))
        self.assertEqual(expense.status, Expense.Status.PENDING)
        self.assertEqual(expense.business, self.business)

    def test_zero_amount_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_expense(amount=Decimal("0.00"))

    def test_negative_amount_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_expense(amount=Decimal("-100.00"))

    def test_future_expense_date_is_rejected(self):
        future_date = timezone.localdate() + timedelta(days=1)
        with self.assertRaises(ValidationError):
            self.create_expense(expense_date=future_date)

    def test_trip_from_another_business_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_expense(business=self.other_business)
    
    def test_approved_expense_requires_reviewer(self):
        with self.assertRaises(ValidationError):
            self.create_expense(
                status=Expense.Status.APPROVED,
                reviewed_at=timezone.now(),
            )

    def test_rejected_expense_requires_reason(self):
        with self.assertRaises(ValidationError):
            self.create_expense(
                status=Expense.Status.REJECTED,
                reviewed_by=self.owner,
                reviewed_at=timezone.now(),
            )

    def test_valid_rejected_expense_can_be_created(self):
        expense = self.create_expense(
            status=Expense.Status.REJECTED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
            rejection_reason="Receipt details are unclear.",
        )

        self.assertEqual(expense.status, Expense.Status.REJECTED)

    def test_cancelled_expense_requires_cancellation_reason(self):
        with self.assertRaises(ValidationError):
            self.create_expense(
                status=Expense.Status.CANCELLED,
                cancelled_by=self.owner,
                cancelled_at=timezone.now(),
            )

    def test_valid_cancelled_expense_can_be_created(self):
        expense = self.create_expense(
            status=Expense.Status.CANCELLED,
            cancelled_by=self.owner,
            cancelled_at=timezone.now(),
            cancellation_reason="Incorrect expense entry.",
        )

        self.assertEqual(expense.status, Expense.Status.CANCELLED)
        
    def test_driver_bata_category_is_available(self):
        expense = self.create_expense(
            category=Expense.Category.DRIVER_BATA,
        )

        self.assertEqual(expense.category, "DRIVER_BATA")
        self.assertEqual(
            expense.get_category_display(),
            "Driver Bata",
        )

    def test_maintenance_category_displays_as_vehicle_repair(self):
        expense = self.create_expense(
            category=Expense.Category.MAINTENANCE,
        )

        self.assertEqual(
            expense.get_category_display(),
            "Vehicle Repair",
        )

    def test_other_category_displays_as_miscellaneous(self):
        expense = self.create_expense(
            category=Expense.Category.OTHER,
        )

        self.assertEqual(
            expense.get_category_display(),
            "Miscellaneous",
        )


class ExpenseReimbursementModelTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919000001003",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Reimbursement Transport",
            phone_number="9876543212",
        )

        self.expense = Expense.objects.create(
            business=self.business,
            category=Expense.Category.FUEL,
            amount=Decimal("2000.00"),
            expense_date=timezone.localdate(),
            description="Driver paid diesel",
            payment_method=Expense.PaymentMethod.CASH,
            paid_by=Expense.PaidBy.DRIVER,
            submitted_by=self.owner,
            status=Expense.Status.APPROVED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

    def create_reimbursement(self, **overrides):
        data = {
            "expense": self.expense,
            "amount": Decimal("500.00"),
            "payment_date": timezone.localdate(),
            "payment_method": Expense.PaymentMethod.UPI,
            "paid_by": self.owner,
        }

        data.update(overrides)

        return ExpenseReimbursement.objects.create(**data)

    def test_valid_reimbursement_can_be_created(self):
        reimbursement = self.create_reimbursement()

        self.assertEqual(
            reimbursement.amount,
            Decimal("500.00"),
        )

    def test_zero_reimbursement_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_reimbursement(amount=Decimal("0.00"))

    def test_future_reimbursement_date_is_rejected(self):
        future_date = timezone.localdate() + timedelta(days=1)

        with self.assertRaises(ValidationError):
            self.create_reimbursement(payment_date=future_date)

    def test_reimbursement_cannot_be_edited(self):
        reimbursement = self.create_reimbursement()

        reimbursement.amount = Decimal("600.00")

        with self.assertRaises(ValidationError):
            reimbursement.save()

    def test_reimbursement_cannot_be_deleted(self):
        reimbursement = self.create_reimbursement()

        with self.assertRaises(ValidationError):
            reimbursement.delete()


class ExpenseAuditLogModelTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            phone_number="+919000001004",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.user,
            business_name="Audit Transport",
            phone_number="9876543213",
        )

        self.expense = Expense.objects.create(
            business=self.business,
            category=Expense.Category.TOLL,
            amount=Decimal("200.00"),
            expense_date=timezone.localdate(),
            description="Highway toll",
            payment_method=Expense.PaymentMethod.CASH,
            paid_by=Expense.PaidBy.OWNER,
            submitted_by=self.user,
        )

    def test_audit_log_can_be_created(self):
        log = ExpenseAuditLog.objects.create(
            expense=self.expense,
            action=ExpenseAuditLog.Action.SUBMITTED,
            performed_by=self.user,
            new_status=Expense.Status.PENDING,
        )

        self.assertEqual(
            log.action,
            ExpenseAuditLog.Action.SUBMITTED,
        )

    def test_audit_log_cannot_be_edited(self):
        log = ExpenseAuditLog.objects.create(
            expense=self.expense,
            action=ExpenseAuditLog.Action.SUBMITTED,
            performed_by=self.user,
        )

        log.reason = "Changed reason"

        with self.assertRaises(ValidationError):
            log.save()

    def test_audit_log_cannot_be_deleted(self):
        log = ExpenseAuditLog.objects.create(
            expense=self.expense,
            action=ExpenseAuditLog.Action.SUBMITTED,
            performed_by=self.user,
        )

        with self.assertRaises(ValidationError):
            log.delete()
class CreateOwnerExpenseServiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919000001101",
            password="TestPassword123!",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919000001102",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Owner Service Transport",
            phone_number="9876500001",
        )

        self.other_business = Business.objects.create(
            owner=self.other_owner,
            business_name="Other Owner Transport",
            phone_number="9876500002",
        )

        start = timezone.now() + timedelta(hours=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="Service Test Customer",
            pickup_location="Chennai",
            drop_location="Coimbatore",
            goods_description="Cement bags",
            load_quantity=Decimal("5.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("10000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=5),
        )

    def create_expense(self, **overrides):
        data = {
            "owner": self.owner,
            "business_id": self.business.id,
            "category": Expense.Category.FUEL,
            "amount": Decimal("2500.00"),
            "expense_date": timezone.localdate(),
            "description": "Diesel expense",
            "payment_method": Expense.PaymentMethod.UPI,
            "paid_by": Expense.PaidBy.OWNER,
            "trip_id": self.trip.id,
        }

        data.update(overrides)

        return create_owner_expense(**data)

    def test_owner_can_create_approved_expense(self):
        expense = self.create_expense()

        self.assertEqual(
            expense.status,
            Expense.Status.APPROVED,
        )

        self.assertEqual(expense.reviewed_by, self.owner)
        self.assertIsNotNone(expense.reviewed_at)
        self.assertEqual(expense.submitted_by, self.owner)

        self.assertEqual(
            ExpenseAuditLog.objects.filter(
                expense=expense,
                action=ExpenseAuditLog.Action.APPROVED,
            ).count(),
            1,
        )

    def test_owner_cannot_use_another_business(self):
        with self.assertRaises(ValidationError):
            self.create_expense(
                business_id=self.other_business.id,
                trip_id=None,
            )

        self.assertEqual(Expense.objects.count(), 0)

    def test_trip_must_belong_to_selected_business(self):
        with self.assertRaises(ValidationError):
            self.create_expense(
                business_id=self.other_business.id,
            )

        self.assertEqual(Expense.objects.count(), 0)

    def test_expense_rolls_back_if_audit_creation_fails(self):
        with patch(
            "expenses.services.ExpenseAuditLog.objects.create",
            side_effect=ValidationError("Simulated audit failure."),
        ):
            with self.assertRaises(ValidationError):
                self.create_expense()

        self.assertEqual(Expense.objects.count(), 0)
        self.assertEqual(ExpenseAuditLog.objects.count(), 0)

class SubmitDriverExpenseServiceTests(TestCase):

    def setUp(self):
        # Create the business owner.
        self.owner = User.objects.create_user(
            phone_number="+919000002001",
            password="TestPassword123!",
        )

        # A staff user is required to verify driver documents.
        self.owner.is_staff = True
        self.owner.save(update_fields=["is_staff"])

        # Create the driver account.
        self.driver_user = User.objects.create_user(
            phone_number="+919000002002",
            password="TestPassword123!",
        )

        # Create the business.
        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Driver Expense Transport",
            phone_number="9876501001",
        )

        # Create a driver profile.
        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Test Driver",
        )

        # Add a verified driving licence.
        DriverDocument.objects.create(
            driver=self.driver,
            document_type=DriverDocument.DocumentType.DRIVING_LICENCE,
            document_file="test_documents/licence.pdf",
            verification_status=DriverDocument.VerificationStatus.VERIFIED,
            verified_at=timezone.now(),
            verified_by=self.owner,
        )

        # Add a verified identity document.
        DriverDocument.objects.create(
            driver=self.driver,
            document_type=DriverDocument.DocumentType.PAN,
            document_file="test_documents/pan.pdf",
            verification_status=DriverDocument.VerificationStatus.VERIFIED,
            verified_at=timezone.now(),
            verified_by=self.owner,
        )

        # Create an active driver-business association.
        self.association = DriverBusiness.objects.create(
            business=self.business,
            driver=self.driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=timezone.localdate(),
            approved_by=self.owner,
            approved_at=timezone.now(),
        )

        # Create a trip assigned to this driver.
        start = timezone.now() + timedelta(hours=1)

        self.trip = Trip.objects.create(
            business=self.business,
            driver=self.driver,
            created_by=self.owner,
            customer_name="Expense Test Customer",
            pickup_location="Chennai",
            drop_location="Madurai",
            goods_description="Rice bags",
            load_quantity=Decimal("5.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("10000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=5),
        )

    def submit_expense(self, **overrides):
        data = {
            "driver_user": self.driver_user,
            "trip_id": self.trip.id,
            "category": Expense.Category.FUEL,
            "amount": Decimal("1500.00"),
            "expense_date": timezone.localdate(),
            "description": "Diesel expense submitted by driver",
            "payment_method": Expense.PaymentMethod.UPI,
        }

        data.update(overrides)

        return submit_driver_expense(**data)

    def test_assigned_driver_can_submit_pending_expense(self):
        expense = self.submit_expense()

        self.assertEqual(expense.business, self.business)
        self.assertEqual(expense.trip, self.trip)
        self.assertEqual(expense.submitted_by, self.driver_user)
        self.assertEqual(expense.paid_by, Expense.PaidBy.DRIVER)
        self.assertEqual(expense.status, Expense.Status.PENDING)

    def test_driver_submission_creates_audit_log(self):
        expense = self.submit_expense()

        log = ExpenseAuditLog.objects.get(
            expense=expense,
            action=ExpenseAuditLog.Action.SUBMITTED,
        )

        self.assertEqual(log.performed_by, self.driver_user)
        self.assertIsNone(log.previous_status)
        self.assertEqual(log.new_status, Expense.Status.PENDING)

    def test_driver_cannot_submit_for_another_drivers_trip(self):
        other_user = User.objects.create_user(
            phone_number="+919000002003",
            password="TestPassword123!",
        )

        with self.assertRaises(ValidationError):
            self.submit_expense(driver_user=other_user)

        self.assertEqual(Expense.objects.count(), 0)

    def test_inactive_driver_cannot_submit_expense(self):
        self.driver.is_active = False
        self.driver.save()

        with self.assertRaises(ValidationError):
            self.submit_expense()

        self.assertEqual(Expense.objects.count(), 0)

    def test_driver_without_verified_documents_cannot_submit(self):
        unverified_user = User.objects.create_user(
            phone_number="+919000002004",
            password="TestPassword123!",
        )

        DriverProfile.objects.create(
            user=unverified_user,
            full_name="Unverified Driver",
        )

        with self.assertRaises(ValidationError):
            self.submit_expense(driver_user=unverified_user)

        self.assertEqual(Expense.objects.count(), 0)

    def test_inactive_business_association_cannot_submit(self):
        self.association.status = (
            DriverBusiness.AssociationStatus.INACTIVE
        )
        self.association.status_reason = "Association deactivated for testing."
        self.association.save()

        with self.assertRaises(ValidationError):
            self.submit_expense()

        self.assertEqual(Expense.objects.count(), 0)

    def test_historical_cancelled_trip_requires_owner_recording(self):
        # Simulate an old cancelled trip without a cancellation timestamp.
        Trip.objects.filter(id=self.trip.id).update(
            status=Trip.Status.CANCELLED,
            cancelled_at=None,
        )

        with self.assertRaisesMessage(
            ValidationError,
            "historical cancelled trip",
        ):
            self.submit_expense()

        self.assertEqual(Expense.objects.count(), 0)

    def test_same_day_cancellation_expense_is_allowed(self):
        cancellation_time = timezone.now()

        Trip.objects.filter(id=self.trip.id).update(
            status=Trip.Status.CANCELLED,
            cancelled_at=cancellation_time,
        )

        expense = self.submit_expense(
            expense_date=timezone.localdate(cancellation_time),
        )

        self.assertEqual(expense.status, Expense.Status.PENDING)

    def test_expense_after_cancellation_date_is_rejected(self):
        cancellation_time = timezone.now() - timedelta(days=1)

        Trip.objects.filter(id=self.trip.id).update(
            status=Trip.Status.CANCELLED,
            cancelled_at=cancellation_time,
        )

        with self.assertRaisesMessage(
            ValidationError,
            "after the trip's cancellation date",
        ):
            self.submit_expense(
                expense_date=timezone.localdate(),
            )

        self.assertEqual(Expense.objects.count(), 0)

    def test_expense_creation_rolls_back_if_audit_creation_fails(self):
        with patch(
            "expenses.services.ExpenseAuditLog.objects.create",
            side_effect=ValidationError("Simulated audit failure."),
        ):
            with self.assertRaises(ValidationError):
                self.submit_expense()

        self.assertEqual(Expense.objects.count(), 0)
        self.assertEqual(ExpenseAuditLog.objects.count(), 0)

class ApproveRejectDriverExpenseServiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919000003001",
            password="TestPassword123!",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919000003002",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Review Transport",
            phone_number="9876503001",
        )

        self.other_business = Business.objects.create(
            owner=self.other_owner,
            business_name="Other Review Transport",
            phone_number="9876503002",
        )

        self.expense = Expense.objects.create(
            business=self.business,
            category=Expense.Category.FUEL,
            amount=Decimal("1800.00"),
            expense_date=timezone.localdate(),
            description="Driver submitted diesel expense",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.DRIVER,
            submitted_by=self.owner,
            status=Expense.Status.PENDING,
        )

    def test_owner_can_approve_pending_expense(self):
        expense = approve_driver_expense(
            owner=self.owner,
            expense_id=self.expense.id,
        )

        self.assertEqual(
            expense.status,
            Expense.Status.APPROVED,
        )
        self.assertEqual(expense.reviewed_by, self.owner)
        self.assertIsNotNone(expense.reviewed_at)
        self.assertEqual(expense.rejection_reason, "")

    def test_approval_creates_audit_log(self):
        approve_driver_expense(
            owner=self.owner,
            expense_id=self.expense.id,
        )

        log = ExpenseAuditLog.objects.get(
            expense=self.expense,
            action=ExpenseAuditLog.Action.APPROVED,
        )

        self.assertEqual(log.performed_by, self.owner)
        self.assertEqual(
            log.previous_status,
            Expense.Status.PENDING,
        )
        self.assertEqual(
            log.new_status,
            Expense.Status.APPROVED,
        )

    def test_owner_can_reject_pending_expense(self):
        expense = reject_driver_expense(
            owner=self.owner,
            expense_id=self.expense.id,
            reason="Receipt is unclear.",
        )

        self.assertEqual(
            expense.status,
            Expense.Status.REJECTED,
        )
        self.assertEqual(expense.reviewed_by, self.owner)
        self.assertIsNotNone(expense.reviewed_at)
        self.assertEqual(
            expense.rejection_reason,
            "Receipt is unclear.",
        )

    def test_rejection_creates_audit_log(self):
        reject_driver_expense(
            owner=self.owner,
            expense_id=self.expense.id,
            reason="Missing receipt details.",
        )

        log = ExpenseAuditLog.objects.get(
            expense=self.expense,
            action=ExpenseAuditLog.Action.REJECTED,
        )

        self.assertEqual(log.performed_by, self.owner)
        self.assertEqual(
            log.previous_status,
            Expense.Status.PENDING,
        )
        self.assertEqual(
            log.new_status,
            Expense.Status.REJECTED,
        )
        self.assertEqual(
            log.reason,
            "Missing receipt details.",
        )

    def test_blank_rejection_reason_is_rejected(self):
        with self.assertRaises(ValidationError):
            reject_driver_expense(
                owner=self.owner,
                expense_id=self.expense.id,
                reason="   ",
            )

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )

    def test_other_owner_cannot_approve_expense(self):
        with self.assertRaises(ValidationError):
            approve_driver_expense(
                owner=self.other_owner,
                expense_id=self.expense.id,
            )

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )

    def test_inactive_business_expense_cannot_be_reviewed(self):
        self.business.is_active = False
        self.business.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            approve_driver_expense(
                owner=self.owner,
                expense_id=self.expense.id,
            )

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )

    def test_already_approved_expense_cannot_be_reviewed_again(self):
        approve_driver_expense(
            owner=self.owner,
            expense_id=self.expense.id,
        )

        with self.assertRaises(ValidationError):
            reject_driver_expense(
                owner=self.owner,
                expense_id=self.expense.id,
                reason="Trying to reject again.",
            )

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.APPROVED,
        )

    def test_already_rejected_expense_cannot_be_reviewed_again(self):
        reject_driver_expense(
            owner=self.owner,
            expense_id=self.expense.id,
            reason="Incorrect receipt.",
        )

        with self.assertRaises(ValidationError):
            approve_driver_expense(
                owner=self.owner,
                expense_id=self.expense.id,
            )

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.REJECTED,
        )

    def test_approval_rolls_back_if_audit_creation_fails(self):
        with patch(
            "expenses.services.ExpenseAuditLog.objects.create",
            side_effect=ValidationError("Simulated audit failure."),
        ):
            with self.assertRaises(ValidationError):
                approve_driver_expense(
                    owner=self.owner,
                    expense_id=self.expense.id,
                )

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )
        self.assertIsNone(self.expense.reviewed_by)
        self.assertIsNone(self.expense.reviewed_at)

        self.assertEqual(
            ExpenseAuditLog.objects.filter(
                expense=self.expense,
            ).count(),
            0,
        )

    def test_rejection_rolls_back_if_audit_creation_fails(self):
        with patch(
            "expenses.services.ExpenseAuditLog.objects.create",
            side_effect=ValidationError("Simulated audit failure."),
        ):
            with self.assertRaises(ValidationError):
                reject_driver_expense(
                    owner=self.owner,
                    expense_id=self.expense.id,
                    reason="Receipt is unclear.",
                )

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )
        self.assertIsNone(self.expense.reviewed_by)
        self.assertIsNone(self.expense.reviewed_at)
        self.assertEqual(self.expense.rejection_reason, "")

        self.assertEqual(
            ExpenseAuditLog.objects.filter(
                expense=self.expense,
            ).count(),
            0,
        )

class OwnerExpenseCreateSerializerTests(TestCase):
    
    def test_valid_pdf_receipt_is_accepted(self):
        receipt = SimpleUploadedFile(
            "receipt.pdf",
            b"%PDF-1.4 test receipt content",
            content_type="application/pdf",
        )

        data = self.valid_data()
        data["receipt"] = receipt

        serializer = self.make_serializer(data)

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_valid_jpeg_receipt_is_accepted(self):
        receipt = SimpleUploadedFile(
            "receipt.jpg",
            b"\xff\xd8\xff test image content",
            content_type="image/jpeg",
        )

        data = self.valid_data()
        data["receipt"] = receipt

        serializer = self.make_serializer(data)

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_valid_png_receipt_is_accepted(self):
        receipt = SimpleUploadedFile(
            "receipt.png",
            b"\x89PNG\r\n\x1a\n test image content",
            content_type="image/png",
        )

        data = self.valid_data()
        data["receipt"] = receipt

        serializer = self.make_serializer(data)

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_invalid_receipt_extension_is_rejected(self):
        receipt = SimpleUploadedFile(
            "receipt.txt",
            b"some text",
            content_type="text/plain",
        )

        data = self.valid_data()
        data["receipt"] = receipt

        serializer = self.make_serializer(data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("receipt", serializer.errors)

    def test_receipt_with_mismatched_content_is_rejected(self):
        receipt = SimpleUploadedFile(
            "receipt.pdf",
            b"This is not a PDF file",
            content_type="application/pdf",
        )

        data = self.valid_data()
        data["receipt"] = receipt

        serializer = self.make_serializer(data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("receipt", serializer.errors)

    def test_receipt_larger_than_5_mb_is_rejected(self):
        receipt = SimpleUploadedFile(
            "large_receipt.pdf",
            b"%PDF-" + (b"A" * (5 * 1024 * 1024)),
            content_type="application/pdf",
        )

        data = self.valid_data()
        data["receipt"] = receipt

        serializer = self.make_serializer(data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("receipt", serializer.errors)

    def test_receipt_is_optional(self):
        data = self.valid_data()

        serializer = self.make_serializer(data)

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        self.assertNotIn("receipt", serializer.validated_data)


    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919000001001",
            password="TestPassword123!",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919000001002",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Owner Transport",
            phone_number="+919000001101",
        )

        self.second_business = Business.objects.create(
            owner=self.owner,
            business_name="Second Transport",
            phone_number="+919000001102",
        )

        self.other_business = Business.objects.create(
            owner=self.other_owner,
            business_name="Other Owner Transport",
            phone_number="+919000001103",
        )

        self.inactive_business = Business.objects.create(
            owner=self.owner,
            business_name="Inactive Transport",
            phone_number="+919000001104",
            is_active=False,
        )

        start = timezone.now() + timedelta(hours=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="Test Customer",
            pickup_location="Chennai",
            drop_location="Madurai",
            goods_description="General goods",
            load_quantity=Decimal("5.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("12000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=5),
        )

        self.second_business_trip = Trip.objects.create(
            business=self.second_business,
            created_by=self.owner,
            customer_name="Second Customer",
            pickup_location="Salem",
            drop_location="Coimbatore",
            goods_description="General goods",
            load_quantity=Decimal("3.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("8000.00"),
            planned_start_datetime=start + timedelta(days=1),
            planned_end_datetime=start + timedelta(days=1, hours=5),
        )

        self.request = SimpleNamespace(user=self.owner)

    def valid_data(self):
        return {
            "business": str(self.business.id),
            "trip": str(self.trip.id),
            "category": Expense.Category.FUEL,
            "amount": "1800.00",
            "expense_date": timezone.localdate().isoformat(),
            "description": "Diesel expense",
            "payment_method": Expense.PaymentMethod.UPI,
            "paid_by": Expense.PaidBy.OWNER,
        }

    def make_serializer(self, data):
        return OwnerExpenseCreateSerializer(
            data=data,
            context={"request": self.request},
        )

    def test_valid_owner_expense_data_is_accepted(self):
        serializer = self.make_serializer(self.valid_data())

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        self.assertEqual(
            serializer.validated_data["business"],
            self.business,
        )

        self.assertEqual(
            serializer.validated_data["trip"],
            self.trip,
        )

    def test_another_owners_business_is_rejected(self):
        data = self.valid_data()
        data["business"] = str(self.other_business.id)

        serializer = self.make_serializer(data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("business", serializer.errors)

    def test_inactive_business_is_rejected(self):
        data = self.valid_data()
        data["business"] = str(self.inactive_business.id)
        data["trip"] = None

        serializer = self.make_serializer(data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("business", serializer.errors)

    def test_trip_from_another_owned_business_is_rejected(self):
        data = self.valid_data()
        data["trip"] = str(self.second_business_trip.id)

        serializer = self.make_serializer(data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("trip", serializer.errors)

    def test_zero_amount_is_rejected(self):
        data = self.valid_data()
        data["amount"] = "0.00"

        serializer = self.make_serializer(data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("amount", serializer.errors)

    def test_negative_amount_is_rejected(self):
        data = self.valid_data()
        data["amount"] = "-100.00"

        serializer = self.make_serializer(data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("amount", serializer.errors)

    def test_future_expense_date_is_rejected(self):
        data = self.valid_data()
        data["expense_date"] = (
            timezone.localdate() + timedelta(days=1)
        ).isoformat()

        serializer = self.make_serializer(data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("expense_date", serializer.errors)

    def test_expense_without_trip_is_accepted(self):
        data = self.valid_data()
        data["trip"] = None

        serializer = self.make_serializer(data)

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        self.assertIsNone(serializer.validated_data["trip"])

    def test_owner_can_select_driver_as_payer(self):
        data = self.valid_data()
        data["paid_by"] = Expense.PaidBy.DRIVER

        serializer = self.make_serializer(data)

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_owner_can_select_business_as_payer(self):
        data = self.valid_data()
        data["paid_by"] = Expense.PaidBy.BUSINESS

        serializer = self.make_serializer(data)

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

class OwnerExpenseAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            phone_number="+919000002001",
            password="TestPassword123!",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919000002002",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="API Test Transport",
            phone_number="+919000002101",
        )

        self.other_business = Business.objects.create(
            owner=self.other_owner,
            business_name="Other API Transport",
            phone_number="+919000002102",
        )
        self.inactive_business = Business.objects.create(
            owner=self.owner,
            business_name="Inactive API Transport",
            phone_number="+919000002103",
            is_active=False,
        )   

        self.url = "/api/expenses/create/"
        self.list_url = "/api/expenses/"

    def valid_data(self):
        return {
            "business": str(self.business.id),
            "category": Expense.Category.FUEL,
            "amount": "1500.00",
            "expense_date": timezone.localdate().isoformat(),
            "description": "Diesel expense",
            "payment_method": Expense.PaymentMethod.UPI,
            "paid_by": Expense.PaidBy.OWNER,
        }

    def test_unauthenticated_user_cannot_create_expense(self):
        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(Expense.objects.count(), 0)

    def test_owner_can_create_expense(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            201,
            response.data,
        )

        expense = Expense.objects.get()

        self.assertEqual(expense.business, self.business)
        self.assertEqual(expense.submitted_by, self.owner)
        self.assertEqual(
            expense.status,
            Expense.Status.APPROVED,
        )

        self.assertEqual(
            expense.reviewed_by,
            self.owner,
        )

        self.assertTrue(response.data["receipt_available"] is False)

    def test_expense_creation_creates_audit_record(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        expense = Expense.objects.get()

        audit = ExpenseAuditLog.objects.get(
            expense=expense,
        )

        self.assertEqual(
            audit.action,
            ExpenseAuditLog.Action.APPROVED,
        )

        self.assertEqual(
            audit.performed_by,
            self.owner,
        )

    def test_owner_cannot_use_another_owners_business(self):
        self.client.force_authenticate(user=self.owner)

        data = self.valid_data()
        data["business"] = str(self.other_business.id)

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Expense.objects.count(), 0)

    def test_owner_can_upload_private_receipt(self):
        self.client.force_authenticate(user=self.owner)

        receipt = SimpleUploadedFile(
            "api_receipt.pdf",
            b"%PDF-1.4 test receipt content",
            content_type="application/pdf",
        )

        data = self.valid_data()
        data["receipt"] = receipt

        response = self.client.post(
            self.url,
            data,
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            201,
            response.data,
        )

        expense = Expense.objects.get()

        self.assertTrue(bool(expense.receipt))
        self.assertTrue(response.data["receipt_available"])

        # Public URLs must remain prohibited.
        with self.assertRaises(ValueError):
            expense.receipt.url
    def create_list_expense(
        self,
        business=None,
        status=Expense.Status.APPROVED,
        expense_date=None,
    ):
        if business is None:
            business = self.business

        owner = business.owner

        data = {
            "business": business,
            "trip": None,
            "category": Expense.Category.FUEL,
            "amount": Decimal("1500.00"),
            "expense_date": expense_date or timezone.localdate(),
            "description": "Expense for listing test",
            "payment_method": Expense.PaymentMethod.UPI,
            "paid_by": Expense.PaidBy.OWNER,
            "submitted_by": owner,
            "status": status,
        }

        if status == Expense.Status.APPROVED:
            data["reviewed_by"] = owner
            data["reviewed_at"] = timezone.now()

        return Expense.objects.create(**data)

    def test_unauthenticated_user_cannot_list_expenses(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 401)

    def test_owner_sees_only_own_business_expenses(self):
        own_expense = self.create_list_expense(
            business=self.business,
        )

        other_expense = self.create_list_expense(
            business=self.other_business,
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)

        returned_ids = {
            str(item["id"]) for item in response.data
        }

        self.assertIn(str(own_expense.id), returned_ids)
        self.assertNotIn(str(other_expense.id), returned_ids)

    def test_owner_can_see_historical_expenses_of_inactive_business(self):
        expense = self.create_list_expense(
            business=self.inactive_business,
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)

        returned_ids = {
            str(item["id"]) for item in response.data
        }

        self.assertIn(str(expense.id), returned_ids)

    def test_business_filter_returns_matching_expenses(self):
        first_expense = self.create_list_expense(
            business=self.business,
        )

        self.create_list_expense(
            business=self.inactive_business,
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            self.list_url,
            {"business": str(self.business.id)},
        )

        self.assertEqual(response.status_code, 200)

        returned_ids = {
            str(item["id"]) for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {str(first_expense.id)},
        )

    def test_status_filter_returns_matching_expenses(self):
        approved_expense = self.create_list_expense(
            status=Expense.Status.APPROVED,
        )

        self.create_list_expense(
            status=Expense.Status.PENDING,
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            self.list_url,
            {"status": Expense.Status.APPROVED},
        )

        self.assertEqual(response.status_code, 200)

        returned_ids = {
            str(item["id"]) for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {str(approved_expense.id)},
        )

    def test_date_range_filter_returns_matching_expenses(self):
        today = timezone.localdate()

        matching_expense = self.create_list_expense(
            expense_date=today - timedelta(days=2),
        )

        self.create_list_expense(
            expense_date=today - timedelta(days=5),
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            self.list_url,
            {
                "start_date": (today - timedelta(days=3)).isoformat(),
                "end_date": (today - timedelta(days=1)).isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)

        returned_ids = {
            str(item["id"]) for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {str(matching_expense.id)},
        )

    def test_invalid_status_filter_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            self.list_url,
            {"status": "NOT_A_VALID_STATUS"},
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_date_range_is_rejected(self):
        today = timezone.localdate()

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            self.list_url,
            {
                "start_date": today.isoformat(),
                "end_date": (
                    today - timedelta(days=1)
                ).isoformat(),
            },
        )

        self.assertEqual(response.status_code, 400)

    def tearDown(self):
        # Remove uploaded test files from private storage.
        for expense in Expense.objects.filter(
            submitted_by=self.owner,
        ):
            if expense.receipt:
                expense.receipt.delete(save=False)


class DriverExpenseSubmitAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        # Business owner.
        self.owner = User.objects.create_user(
            phone_number="+919000003001",
            password="TestPassword123!",
        )

        self.owner.is_staff = True
        self.owner.save(update_fields=["is_staff"])

        # Driver account.
        self.driver_user = User.objects.create_user(
            phone_number="+919000003002",
            password="TestPassword123!",
        )

        # Business.
        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Driver API Test Transport",
            phone_number="9876503001",
        )

        # Driver profile.
        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="API Test Driver",
        )

        # Verified driving licence.
        DriverDocument.objects.create(
            driver=self.driver,
            document_type=DriverDocument.DocumentType.DRIVING_LICENCE,
            document_file="test_documents/api_licence.pdf",
            verification_status=DriverDocument.VerificationStatus.VERIFIED,
            verified_at=timezone.now(),
            verified_by=self.owner,
        )

        # Verified identity document.
        DriverDocument.objects.create(
            driver=self.driver,
            document_type=DriverDocument.DocumentType.PAN,
            document_file="test_documents/api_pan.pdf",
            verification_status=DriverDocument.VerificationStatus.VERIFIED,
            verified_at=timezone.now(),
            verified_by=self.owner,
        )

        # Active driver-business association.
        self.association = DriverBusiness.objects.create(
            business=self.business,
            driver=self.driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=timezone.localdate(),
            approved_by=self.owner,
            approved_at=timezone.now(),
        )

        # Trip assigned to this driver.
        start = timezone.now() + timedelta(hours=1)

        self.trip = Trip.objects.create(
            business=self.business,
            driver=self.driver,
            created_by=self.owner,
            customer_name="API Test Customer",
            pickup_location="Chennai",
            drop_location="Madurai",
            goods_description="Rice bags",
            load_quantity=Decimal("5.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("10000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=5),
        )

        self.url = "/api/expenses/driver-submit/"

    def valid_data(self):

        return {
            "trip": str(self.trip.id),
            "category": Expense.Category.FUEL,
            "amount": "1500.00",
            "expense_date": timezone.localdate().isoformat(),
            "description": "Diesel expense submitted by driver",
            "payment_method": Expense.PaymentMethod.UPI,
        }
    
    
    def create_pending_expense(self):
        self.client.force_authenticate(user=self.driver_user)

        response = self.client.post(
        self.url,
        self.valid_data(),
        format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)

        return Expense.objects.get()

    def test_unauthenticated_user_cannot_submit_expense(self):

        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(Expense.objects.count(), 0)

    def test_assigned_driver_can_submit_expense(self):

        self.client.force_authenticate(
            user=self.driver_user,
        )

        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            201,
            response.data,
        )

        expense = Expense.objects.get()

        self.assertEqual(expense.business, self.business)
        self.assertEqual(expense.trip, self.trip)
        self.assertEqual(expense.submitted_by, self.driver_user)
        self.assertEqual(expense.paid_by, Expense.PaidBy.DRIVER)
        self.assertEqual(expense.status, Expense.Status.PENDING)

        self.assertTrue(
            response.data["receipt_available"] is False
        )

    def test_driver_submission_creates_audit_record(self):

        self.client.force_authenticate(
            user=self.driver_user,
        )

        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        expense = Expense.objects.get()

        audit = ExpenseAuditLog.objects.get(
            expense=expense,
            action=ExpenseAuditLog.Action.SUBMITTED,
        )

        self.assertEqual(audit.performed_by, self.driver_user)
        self.assertEqual(audit.new_status, Expense.Status.PENDING)

    def test_user_without_driver_profile_cannot_submit(self):

        user_without_profile = User.objects.create_user(
            phone_number="+919000003003",
            password="TestPassword123!",
        )

        self.client.force_authenticate(
            user=user_without_profile,
        )

        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Expense.objects.count(), 0)

    def test_driver_cannot_submit_for_another_drivers_trip(self):

        other_user = User.objects.create_user(
            phone_number="+919000003004",
            password="TestPassword123!",
        )

        self.client.force_authenticate(
            user=other_user,
        )

        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Expense.objects.count(), 0)

    def test_client_cannot_override_driver_business_or_status(self):

        self.client.force_authenticate(
            user=self.driver_user,
        )

        data = self.valid_data()

        data.update({
            "business": str(self.business.id),
            "driver": str(self.driver.id),
            "paid_by": Expense.PaidBy.OWNER,
            "status": Expense.Status.APPROVED,
        })

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            201,
            response.data,
        )

        expense = Expense.objects.get()

        self.assertEqual(expense.submitted_by, self.driver_user)
        self.assertEqual(expense.business, self.business)
        self.assertEqual(expense.paid_by, Expense.PaidBy.DRIVER)
        self.assertEqual(expense.status, Expense.Status.PENDING)

    def test_future_expense_date_is_rejected(self):

        self.client.force_authenticate(
            user=self.driver_user,
        )

        data = self.valid_data()
        data["expense_date"] = (
            timezone.localdate() + timedelta(days=1)
        ).isoformat()

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Expense.objects.count(), 0)
    
    def test_driver_can_upload_private_pdf_receipt(self):
        self.client.force_authenticate(
            user=self.driver_user,
        )

        receipt = SimpleUploadedFile(
            "driver_receipt.pdf",
            b"%PDF-1.4 test receipt content",
            content_type="application/pdf",
        )

        data = self.valid_data()
        data["receipt"] = receipt

        response = self.client.post(
            self.url,
            data,
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            201,
            response.data,
        )

        expense = Expense.objects.get()

        self.assertTrue(bool(expense.receipt))
        self.assertTrue(response.data["receipt_available"])

        # Private receipts must not have public URLs.
        with self.assertRaises(ValueError):
            expense.receipt.url

    def test_driver_upload_invalid_pdf_is_rejected(self):
        self.client.force_authenticate(
            user=self.driver_user,
        )

        receipt = SimpleUploadedFile(
            "fake_receipt.pdf",
            b"This is not a real PDF file",
            content_type="application/pdf",
        )

        data = self.valid_data()
        data["receipt"] = receipt

        response = self.client.post(
            self.url,
            data,
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            400,
            response.data,
        )

        self.assertEqual(Expense.objects.count(), 0)
        
    def test_driver_can_withdraw_own_pending_expense(self):
        expense = self.create_pending_expense()

        response = self.client.post(
            f"/api/expenses/{expense.id}/withdraw/",
            {"reason": "Entered the wrong amount."},
            format="json",
    )

        self.assertEqual(response.status_code, 200, response.data)

        expense.refresh_from_db()

        self.assertEqual(expense.status, Expense.Status.WITHDRAWN)
        self.assertEqual(expense.withdrawn_by, self.driver_user)
        self.assertIsNotNone(expense.withdrawn_at)
        self.assertEqual(
            expense.withdrawal_reason,
            "Entered the wrong amount.",
    )

        audit = ExpenseAuditLog.objects.get(
            expense=expense,
            action=ExpenseAuditLog.Action.WITHDRAWN,
    )

        self.assertEqual(audit.performed_by, self.driver_user)
        self.assertEqual(audit.previous_status, Expense.Status.PENDING)
        self.assertEqual(audit.new_status, Expense.Status.WITHDRAWN)


    def test_unauthenticated_user_cannot_withdraw_expense(self):
        expense = self.create_pending_expense()
        self.client.force_authenticate(user=None)

        response = self.client.post(
            f"/api/expenses/{expense.id}/withdraw/",
            {"reason": "Wrong entry."},
            format="json",
    )

        self.assertEqual(response.status_code, 401)

        expense.refresh_from_db()
        self.assertEqual(expense.status, Expense.Status.PENDING)


    def test_another_driver_cannot_withdraw_expense(self):
        expense = self.create_pending_expense()

        another_driver = User.objects.create_user(
            phone_number="+919000003099",
            password="TestPassword123!",
    )

        self.client.force_authenticate(user=another_driver)

        response = self.client.post(
            f"/api/expenses/{expense.id}/withdraw/",
            {"reason": "Trying to withdraw another driver's expense."},
            format="json",
    )

        self.assertEqual(response.status_code, 400)

        expense.refresh_from_db()
        self.assertEqual(expense.status, Expense.Status.PENDING)


    def test_withdrawal_requires_a_reason(self):
        expense = self.create_pending_expense()

        response = self.client.post(
            f"/api/expenses/{expense.id}/withdraw/",
            {"reason": "   "},
            format="json",
    )

        self.assertEqual(response.status_code, 400)

        expense.refresh_from_db()
        self.assertEqual(expense.status, Expense.Status.PENDING)


    def test_driver_cannot_withdraw_same_expense_twice(self):
        expense = self.create_pending_expense()

        url = f"/api/expenses/{expense.id}/withdraw/"

        first_response = self.client.post(
            url,
            {"reason": "Incorrect amount."},
            format="json",
    )

        self.assertEqual(first_response.status_code, 200)

        second_response = self.client.post(
                url,
            {"reason": "Trying again."},
            format="json",
    )

        self.assertEqual(second_response.status_code, 400)

        self.assertEqual(
            ExpenseAuditLog.objects.filter(
            expense=expense,
            action=ExpenseAuditLog.Action.WITHDRAWN,
            ).count(),
            1,
    )



class OwnerExpenseRejectAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            phone_number="+919000004001",
            password="TestPassword123!",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919000004002",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Rejection API Transport",
            phone_number="9876504001",
        )

        self.expense = Expense.objects.create(
            business=self.business,
            category=Expense.Category.FUEL,
            amount=Decimal("1800.00"),
            expense_date=timezone.localdate(),
            description="Driver submitted diesel expense",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.DRIVER,
            submitted_by=self.owner,
            status=Expense.Status.PENDING,
        )

        self.url = (
            f"/api/expenses/{self.expense.id}/reject/"
        )

    def test_owner_can_reject_pending_expense(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.url,
            {
                "rejection_reason": "Receipt is unclear.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            200,
            response.data,
        )

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.REJECTED,
        )

        self.assertEqual(
            self.expense.rejection_reason,
            "Receipt is unclear.",
        )

        self.assertEqual(
            self.expense.reviewed_by,
            self.owner,
        )

    def test_rejection_creates_audit_record(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.url,
            {
                "rejection_reason": "Missing receipt.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        audit = ExpenseAuditLog.objects.get(
            expense=self.expense,
            action=ExpenseAuditLog.Action.REJECTED,
        )

        self.assertEqual(audit.performed_by, self.owner)
        self.assertEqual(
            audit.previous_status,
            Expense.Status.PENDING,
        )
        self.assertEqual(
            audit.new_status,
            Expense.Status.REJECTED,
        )

    def test_unauthenticated_user_cannot_reject_expense(self):
        response = self.client.post(
            self.url,
            {
                "rejection_reason": "Receipt is unclear.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_rejection_without_reason_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )

    def test_rejection_with_blank_reason_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.url,
            {
                "rejection_reason": "   ",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )

    def test_another_owner_cannot_reject_expense(self):
        self.client.force_authenticate(user=self.other_owner)

        response = self.client.post(
            self.url,
            {
                "rejection_reason": "Trying to reject another owner's expense.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )


class OwnerExpenseApproveAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            phone_number="+919000004011",
            password="TestPassword123!",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919000004012",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Approval API Transport",
            phone_number="9876504011",
        )

        self.expense = Expense.objects.create(
            business=self.business,
            category=Expense.Category.FUEL,
            amount=Decimal("1800.00"),
            expense_date=timezone.localdate(),
            description="Driver submitted diesel expense",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.DRIVER,
            submitted_by=self.owner,
            status=Expense.Status.PENDING,
        )

        self.url = (
            f"/api/expenses/{self.expense.id}/approve/"
        )

    def test_owner_can_approve_pending_expense(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            200,
            response.data,
        )

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.APPROVED,
        )

        self.assertEqual(
            self.expense.reviewed_by,
            self.owner,
        )

        self.assertIsNotNone(self.expense.reviewed_at)

    def test_approval_creates_audit_record(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        audit = ExpenseAuditLog.objects.get(
            expense=self.expense,
            action=ExpenseAuditLog.Action.APPROVED,
        )

        self.assertEqual(audit.performed_by, self.owner)

        self.assertEqual(
            audit.previous_status,
            Expense.Status.PENDING,
        )

        self.assertEqual(
            audit.new_status,
            Expense.Status.APPROVED,
        )

    def test_unauthenticated_user_cannot_approve_expense(self):
        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_another_owner_cannot_approve_expense(self):
        self.client.force_authenticate(user=self.other_owner)

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )

    def test_already_approved_expense_cannot_be_approved_again(self):
        self.client.force_authenticate(user=self.owner)

        first_response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(first_response.status_code, 200)

        second_response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(second_response.status_code, 400)

    def test_rejected_expense_cannot_be_approved(self):
        self.client.force_authenticate(user=self.owner)

        self.expense.status = Expense.Status.REJECTED
        self.expense.reviewed_by = self.owner
        self.expense.reviewed_at = timezone.now()
        self.expense.rejection_reason = "Receipt is unclear."
        self.expense.save()

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.REJECTED,
        )
        
class ExpenseReceiptAccessServiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919000005001",
            password="TestPassword123!",
        )

        self.driver_user = User.objects.create_user(
            phone_number="+919000005002",
            password="TestPassword123!",
        )

        self.other_user = User.objects.create_user(
            phone_number="+919000005003",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Receipt Access Transport",
            phone_number="9876505001",
        )

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Receipt Test Driver",
        )

        self.expense = Expense.objects.create(
            business=self.business,
            category=Expense.Category.FUEL,
            amount=Decimal("1500.00"),
            expense_date=timezone.localdate(),
            description="Diesel expense",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.DRIVER,
            submitted_by=self.driver_user,
            receipt="expenses/receipts/test_receipt.pdf",
            status=Expense.Status.PENDING,
        )

    def test_business_owner_can_access_receipt(self):
        expense = get_expense_for_receipt_download(
            user=self.owner,
            expense_id=self.expense.id,
        )

        self.assertEqual(expense.id, self.expense.id)

    def test_active_submitting_driver_can_access_receipt(self):
        expense = get_expense_for_receipt_download(
            user=self.driver_user,
            expense_id=self.expense.id,
        )

        self.assertEqual(expense.id, self.expense.id)

    def test_inactive_submitting_driver_cannot_access_receipt(self):
        self.driver.is_active = False
        self.driver.save()

        with self.assertRaisesMessage(
            ValidationError,
            "Receipt not found.",
        ):
            get_expense_for_receipt_download(
                user=self.driver_user,
                expense_id=self.expense.id,
            )

    def test_other_user_cannot_access_receipt(self):
        with self.assertRaisesMessage(
            ValidationError,
            "Receipt not found.",
        ):
            get_expense_for_receipt_download(
                user=self.other_user,
                expense_id=self.expense.id,
            )

    def test_missing_receipt_cannot_be_accessed(self):
        self.expense.receipt = ""
        self.expense.save()

        with self.assertRaisesMessage(
            ValidationError,
            "Receipt not found.",
        ):
            get_expense_for_receipt_download(
                user=self.owner,
                expense_id=self.expense.id,
            )

    def test_nonexistent_expense_cannot_be_accessed(self):
        import uuid

        with self.assertRaisesMessage(
            ValidationError,
            "Receipt not found.",
        ):
            get_expense_for_receipt_download(
                user=self.owner,
                expense_id=uuid.uuid4(),
            )
            

class ExpenseReceiptDownloadAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            phone_number="+919000004101",
            password="TestPassword123!",
        )

        self.driver_user = User.objects.create_user(
            phone_number="+919000004102",
            password="TestPassword123!",
        )

        self.other_user = User.objects.create_user(
            phone_number="+919000004103",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Receipt Download Transport",
            phone_number="9876504101",
        )

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Test Receipt Driver",
        )

        self.expense = Expense.objects.create(
            business=self.business,
            category=Expense.Category.FUEL,
            amount=Decimal("1500.00"),
            expense_date=timezone.localdate(),
            description="Diesel expense with receipt",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.DRIVER,
            submitted_by=self.driver_user,
            status=Expense.Status.PENDING,
        )

        # Attach a real test receipt file.
        self.expense.receipt.save(
            "fuel_receipt.pdf",
            SimpleUploadedFile(
                "fuel_receipt.pdf",
                b"Test receipt file content",
                content_type="application/pdf",
            ),
            save=True,
        )

        self.url = (
            f"/api/expenses/{self.expense.id}/receipt/"
        )

    def tearDown(self):
        # Remove the uploaded test file from private storage.
        if self.expense.receipt:
            self.expense.receipt.storage.delete(
                self.expense.receipt.name
            )

    def test_business_owner_can_download_receipt(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        downloaded_content = b"".join(
            response.streaming_content
        )

        self.assertEqual(
            downloaded_content,
            b"Test receipt file content",
        )

        self.assertIn(
            "attachment",
            response["Content-Disposition"],
        )

        self.assertEqual(
            response["X-Content-Type-Options"],
            "nosniff",
        )

    def test_active_submitting_driver_can_download_receipt(self):
        self.client.force_authenticate(
            user=self.driver_user
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        downloaded_content = b"".join(
            response.streaming_content
        )

        self.assertEqual(
            downloaded_content,
            b"Test receipt file content",
        )

    def test_inactive_submitting_driver_cannot_download_receipt(self):
        self.driver.is_active = False
        self.driver.save()

        self.client.force_authenticate(
            user=self.driver_user
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_other_user_cannot_download_receipt(self):
        self.client.force_authenticate(
            user=self.other_user
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_missing_receipt_returns_404(self):
        self.expense.receipt = ""
        self.expense.save()

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_missing_physical_file_returns_404(self):
        # Delete the physical file but keep its database reference.
        self.expense.receipt.storage.delete(
            self.expense.receipt.name
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_user_cannot_download_receipt(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 401)


class TotalTripExpenseServiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919000006001",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Trip Expense Calculation",
            phone_number="9876506001",
        )

        start = timezone.now() + timedelta(hours=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="Calculation Test Customer",
            pickup_location="Chennai",
            drop_location="Madurai",
            goods_description="Rice bags",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("15000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=5),
        )
        
    def test_withdrawn_expense_is_excluded_from_trip_total(self):
        self.create_expense(
        "1000.00",
        Expense.Status.WITHDRAWN,
    )

        total = get_total_approved_trip_expenses(
        trip=self.trip
    )

        self.assertEqual(total, Decimal("0.00"))


    def test_cancelled_expense_is_excluded_from_trip_total(self):
        self.create_expense(
        "1000.00",
        Expense.Status.CANCELLED,
    )

        total = get_total_approved_trip_expenses(
        trip=self.trip
    )

        self.assertEqual(total, Decimal("0.00"))


    def test_reimbursement_does_not_change_trip_expense_total(self):
        expense = self.create_expense(
        "2000.00",
        Expense.Status.APPROVED,
        paid_by=Expense.PaidBy.DRIVER,
    )

        ExpenseReimbursement.objects.create(
        expense=expense,
        amount=Decimal("500.00"),
        payment_date=timezone.localdate(),
        payment_method=Expense.PaymentMethod.UPI,
        paid_by=self.owner,
    )

        total = get_total_approved_trip_expenses(
        trip=self.trip
    )

        self.assertEqual(total, Decimal("2000.00"))

    def create_expense(
        self,
        amount,
        status,
        paid_by=Expense.PaidBy.OWNER,
):
        extra_fields = {}

        if status in (
        Expense.Status.APPROVED,
        Expense.Status.REJECTED,
    ):
            extra_fields.update({
            "reviewed_by": self.owner,
            "reviewed_at": timezone.now(),
        })

        if status == Expense.Status.REJECTED:
            extra_fields["rejection_reason"] = "Invalid expense entry."

        if status == Expense.Status.WITHDRAWN:
            extra_fields.update({
            "withdrawn_by": self.owner,
            "withdrawn_at": timezone.now(),
            "withdrawal_reason": "Incorrect expense entry.",
        })

        if status == Expense.Status.CANCELLED:
            extra_fields.update({
            "cancelled_by": self.owner,
            "cancelled_at": timezone.now(),
            "cancellation_reason": "Duplicate expense entry.",
        })

        return Expense.objects.create(
        business=self.business,
        trip=self.trip,
        category=Expense.Category.FUEL,
        amount=Decimal(amount),
        expense_date=timezone.localdate(),
        description="Trip expense test",
        payment_method=Expense.PaymentMethod.UPI,
        paid_by=paid_by,
        submitted_by=self.owner,
        status=status,
        **extra_fields,
    )
    def test_trip_without_expenses_returns_zero(self):
        total = get_total_approved_trip_expenses(
            trip=self.trip
        )

        self.assertEqual(total, Decimal("0.00"))

    def test_multiple_approved_expenses_are_summed(self):
        self.create_expense("2500.00", Expense.Status.APPROVED)
        self.create_expense("500.00", Expense.Status.APPROVED)

        total = get_total_approved_trip_expenses(
            trip=self.trip
        )

        self.assertEqual(total, Decimal("3000.00"))

    def test_pending_expense_is_excluded(self):
        self.create_expense("1000.00", Expense.Status.PENDING)

        total = get_total_approved_trip_expenses(
            trip=self.trip
        )

        self.assertEqual(total, Decimal("0.00"))

    def test_rejected_expense_is_excluded(self):
        self.create_expense("1000.00", Expense.Status.REJECTED)

        total = get_total_approved_trip_expenses(
            trip=self.trip
        )

        self.assertEqual(total, Decimal("0.00"))

    def test_total_increases_after_expense_is_approved(self):
        expense = self.create_expense(
            "1500.00",
            Expense.Status.PENDING,
        )

        initial_total = get_total_approved_trip_expenses(
            trip=self.trip
        )

        self.assertEqual(initial_total, Decimal("0.00"))

        approve_driver_expense(
            owner=self.owner,
            expense_id=expense.id,
        )

        updated_total = get_total_approved_trip_expenses(
            trip=self.trip
        )

        self.assertEqual(updated_total, Decimal("1500.00"))
        
class OwnerExpenseCancelAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            phone_number="+919000005001",
            password="TestPassword123!",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919000005002",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Cancellation Transport",
            phone_number="9876505001",
        )

        self.expense = Expense.objects.create(
            business=self.business,
            category=Expense.Category.FUEL,
            amount=Decimal("2000.00"),
            expense_date=timezone.localdate(),
            description="Diesel expense",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.DRIVER,
            submitted_by=self.owner,
            status=Expense.Status.PENDING,
        )

        self.url = f"/api/expenses/{self.expense.id}/cancel/"

    def cancel(self, reason="Duplicate expense entry."):
        self.client.force_authenticate(user=self.owner)

        return self.client.post(
            self.url,
            {"reason": reason},
            format="json",
        )

    def make_expense_approved(self):
        self.expense.status = Expense.Status.APPROVED
        self.expense.reviewed_by = self.owner
        self.expense.reviewed_at = timezone.now()
        self.expense.save()

    def test_owner_can_cancel_pending_expense(self):
        response = self.cancel()

        self.assertEqual(response.status_code, 200, response.data)

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.CANCELLED,
        )
        self.assertEqual(self.expense.cancelled_by, self.owner)
        self.assertIsNotNone(self.expense.cancelled_at)
        self.assertEqual(
            self.expense.cancellation_reason,
            "Duplicate expense entry.",
        )

    def test_owner_can_cancel_approved_expense(self):
        self.make_expense_approved()

        response = self.cancel("Incorrect expense entry.")

        self.assertEqual(response.status_code, 200, response.data)

        self.expense.refresh_from_db()

        self.assertEqual(
            self.expense.status,
            Expense.Status.CANCELLED,
        )

    def test_cancellation_creates_audit_record(self):
        response = self.cancel()

        self.assertEqual(response.status_code, 200, response.data)

        audit = ExpenseAuditLog.objects.get(
            expense=self.expense,
            action=ExpenseAuditLog.Action.CANCELLED,
        )

        self.assertEqual(audit.performed_by, self.owner)
        self.assertEqual(
            audit.previous_status,
            Expense.Status.PENDING,
        )
        self.assertEqual(
            audit.new_status,
            Expense.Status.CANCELLED,
        )

    def test_unauthenticated_user_cannot_cancel_expense(self):
        response = self.client.post(
            self.url,
            {"reason": "Duplicate entry."},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_another_owner_cannot_cancel_expense(self):
        self.client.force_authenticate(user=self.other_owner)

        response = self.client.post(
            self.url,
            {"reason": "Trying to cancel another owner's expense."},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.expense.refresh_from_db()
        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )

    def test_cancellation_requires_a_reason(self):
        response = self.cancel("   ")

        self.assertEqual(response.status_code, 400)

        self.expense.refresh_from_db()
        self.assertEqual(
            self.expense.status,
            Expense.Status.PENDING,
        )

    def test_rejected_expense_cannot_be_cancelled(self):
        self.expense.status = Expense.Status.REJECTED
        self.expense.reviewed_by = self.owner
        self.expense.reviewed_at = timezone.now()
        self.expense.rejection_reason = "Invalid receipt."
        self.expense.save()

        response = self.cancel()

        self.assertEqual(response.status_code, 400)

        self.expense.refresh_from_db()
        self.assertEqual(
            self.expense.status,
            Expense.Status.REJECTED,
        )

    def test_expense_with_reimbursement_cannot_be_cancelled(self):
        self.make_expense_approved()

        ExpenseReimbursement.objects.create(
            expense=self.expense,
            amount=Decimal("500.00"),
            payment_date=timezone.localdate(),
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=self.owner,
        )

        response = self.cancel()

        self.assertEqual(response.status_code, 400)

        self.expense.refresh_from_db()
        self.assertEqual(
            self.expense.status,
            Expense.Status.APPROVED,
        )

        self.assertFalse(
            ExpenseAuditLog.objects.filter(
                expense=self.expense,
                action=ExpenseAuditLog.Action.CANCELLED,
            ).exists()
        )

    def test_cancelled_expense_cannot_be_cancelled_again(self):
        first_response = self.cancel()
        self.assertEqual(first_response.status_code, 200)

        second_response = self.cancel("Trying again.")

        self.assertEqual(second_response.status_code, 400)

        self.assertEqual(
            ExpenseAuditLog.objects.filter(
                expense=self.expense,
                action=ExpenseAuditLog.Action.CANCELLED,
            ).count(),
            1,
        )
        
class OwnerExpenseReimbursementAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            phone_number="+919000006001",
            password="TestPassword123!",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919000006002",
            password="TestPassword123!",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Reimbursement API Transport",
            phone_number="9876506001",
        )

        self.expense = Expense.objects.create(
            business=self.business,
            category=Expense.Category.FUEL,
            amount=Decimal("2000.00"),
            expense_date=timezone.localdate(),
            description="Driver paid diesel",
            payment_method=Expense.PaymentMethod.UPI,
            paid_by=Expense.PaidBy.DRIVER,
            submitted_by=self.owner,
            status=Expense.Status.APPROVED,
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

        self.url = (
            f"/api/expenses/{self.expense.id}/reimbursements/"
        )

    def valid_data(self, **overrides):
        data = {
            "amount": "500.00",
            "payment_date": str(timezone.localdate()),
            "payment_method": Expense.PaymentMethod.UPI,
            "reference_note": "First partial reimbursement",
        }

        data.update(overrides)
        return data

    def record_reimbursement(self, **overrides):
        self.client.force_authenticate(user=self.owner)

        return self.client.post(
            self.url,
            self.valid_data(**overrides),
            format="json",
        )

    def test_owner_can_record_partial_reimbursement(self):
        response = self.record_reimbursement()

        self.assertEqual(response.status_code, 201, response.data)

        reimbursement = ExpenseReimbursement.objects.get(
            expense=self.expense
        )

        self.assertEqual(
            reimbursement.amount,
            Decimal("500.00"),
        )
        self.assertEqual(reimbursement.paid_by, self.owner)

    def test_owner_can_record_multiple_partial_reimbursements(self):
        first = self.record_reimbursement(
            amount="500.00",
        )

        second = self.record_reimbursement(
            amount="700.00",
        )

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)

        total = ExpenseReimbursement.objects.filter(
            expense=self.expense
        ).aggregate(total=Sum("amount"))["total"]

        self.assertEqual(total, Decimal("1200.00"))

    def test_owner_can_reimburse_full_remaining_amount(self):
        first = self.record_reimbursement(amount="500.00")
        self.assertEqual(first.status_code, 201, first.data)

        second = self.record_reimbursement(amount="1500.00")

        self.assertEqual(second.status_code, 201, second.data)

        total = ExpenseReimbursement.objects.filter(
            expense=self.expense
        ).aggregate(total=Sum("amount"))["total"]

        self.assertEqual(total, Decimal("2000.00"))

    def test_reimbursement_cannot_exceed_original_expense_amount(self):
        response = self.record_reimbursement(
            amount="2000.01",
        )

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            ExpenseReimbursement.objects.filter(
                expense=self.expense
            ).exists()
        )

    def test_reimbursement_cannot_exceed_remaining_amount(self):
        first = self.record_reimbursement(amount="1500.00")
        self.assertEqual(first.status_code, 201, first.data)

        second = self.record_reimbursement(amount="500.01")

        self.assertEqual(second.status_code, 400)

        total = ExpenseReimbursement.objects.filter(
            expense=self.expense
        ).aggregate(total=Sum("amount"))["total"]

        self.assertEqual(total, Decimal("1500.00"))

    def test_unauthenticated_user_cannot_record_reimbursement(self):
        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_another_owner_cannot_record_reimbursement(self):
        self.client.force_authenticate(user=self.other_owner)

        response = self.client.post(
            self.url,
            self.valid_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            ExpenseReimbursement.objects.filter(
                expense=self.expense
            ).exists()
        )

    def test_pending_expense_cannot_be_reimbursed(self):
        self.expense.status = Expense.Status.PENDING
        self.expense.reviewed_by = None
        self.expense.reviewed_at = None
        self.expense.save()

        response = self.record_reimbursement()

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            ExpenseReimbursement.objects.filter(
                expense=self.expense
            ).exists()
        )

    def test_owner_paid_expense_cannot_be_reimbursed(self):
        self.expense.paid_by = Expense.PaidBy.OWNER
        self.expense.save()

        response = self.record_reimbursement()

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            ExpenseReimbursement.objects.filter(
                expense=self.expense
            ).exists()
        )

    def test_reimbursement_creates_audit_record(self):
        response = self.record_reimbursement()

        self.assertEqual(response.status_code, 201, response.data)

        audit = ExpenseAuditLog.objects.get(
            expense=self.expense,
            action=ExpenseAuditLog.Action.REIMBURSEMENT_RECORDED,
        )

        self.assertEqual(audit.performed_by, self.owner)
        self.assertEqual(
            audit.previous_status,
            Expense.Status.APPROVED,
        )
        self.assertEqual(
            audit.new_status,
            Expense.Status.APPROVED,
        )

    def test_zero_reimbursement_is_rejected(self):
        response = self.record_reimbursement(amount="0.00")

        self.assertEqual(response.status_code, 400)

    def test_future_payment_date_is_rejected(self):
        future_date = timezone.localdate() + timedelta(days=1)

        response = self.record_reimbursement(
            payment_date=str(future_date),
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_payment_method_is_rejected(self):
        response = self.record_reimbursement(
            payment_method="INVALID",
        )

        self.assertEqual(response.status_code, 400)