from datetime import timedelta
from decimal import Decimal
import uuid
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from businesses.models import Business
from trips.models import Trip
from .models import (
    Commission,
    Payment,
    Refund,
    DriverPayment,
    DriverPaymentTransaction,
    Settlement,
    FinancialAdjustment,
    FinancialAuditLog,
)

from .serializers import CommissionInputSerializer

from .services import (
    create_customer_payment,
    create_customer_refund,
    get_customer_outstanding,
    get_eligible_business_collections,
    get_driver_payment_summary,
    create_driver_payment_transaction,
    create_settlement,
    get_trip_financial_summary,
    create_rent_adjustment,
    create_commission_adjustment,
    get_adjusted_trip_rent,
    get_adjusted_commission_amount,
)
from drivers.models import (
    DriverProfile,
    DriverDocument,
    DriverBusiness,
)

from unittest.mock import patch

from django.urls import reverse
from rest_framework.test import APIClient

class CommissionModelTests(TestCase):

    def setUp(self):
        # Create a test user using ManiLoad's custom UserManager.
        self.user = User.objects.create_user(
            phone_number="+919876543210",
            password="test-password",
        )

        # Create the test business.
        self.business = Business.objects.create(
            owner=self.user,
            business_name="Test Transport",
            phone_number="+919876543210",
        )

        # Create a Draft trip.
        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.user,
            customer_name="Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.DRAFT,
        )

    def create_broker_commission(
        self,
        calculation_method=Commission.CalculationMethod.PERCENTAGE,
        percentage_rate=Decimal("5.00"),
        fixed_amount=None,
        calculated_amount=Decimal("1000.00"),
        business=None,
        recipient_name="Test Broker",
    ):
        return Commission(
            trip=self.trip,
            business=business or self.business,
            commission_type=Commission.CommissionType.BROKER,
            calculation_method=calculation_method,
            percentage_rate=percentage_rate,
            fixed_amount=fixed_amount,
            calculation_base=Decimal("20000.00"),
            calculated_amount=calculated_amount,
            payer_type=Commission.PayerType.BUSINESS,
            recipient_type=Commission.RecipientType.BROKER,
            recipient_name=recipient_name,
            created_by=self.user,
        )

    def test_valid_percentage_commission(self):
        commission = self.create_broker_commission()

        commission.full_clean()

        self.assertEqual(
            commission.calculated_amount,
            Decimal("1000.00"),
        )

    def test_valid_fixed_commission(self):
        commission = self.create_broker_commission(
            calculation_method=Commission.CalculationMethod.FIXED,
            percentage_rate=None,
            fixed_amount=Decimal("500.00"),
            calculated_amount=Decimal("500.00"),
        )

        commission.full_clean()

        self.assertEqual(
            commission.calculated_amount,
            Decimal("500.00"),
        )

    def test_incorrect_percentage_calculation_is_rejected(self):
        commission = self.create_broker_commission(
            calculated_amount=Decimal("900.00"),
        )

        with self.assertRaises(ValidationError):
            commission.full_clean()

    def test_business_mismatch_is_rejected(self):
        another_business = Business.objects.create(
            owner=self.user,
            business_name="Another Transport",
            phone_number="+919876543211",
        )

        commission = self.create_broker_commission(
            business=another_business,
        )

        with self.assertRaises(ValidationError):
            commission.full_clean()

    def test_missing_broker_name_is_rejected(self):
        commission = self.create_broker_commission(
            recipient_name="",
        )

        with self.assertRaises(ValidationError):
            commission.full_clean()
            
    def test_missing_percentage_rate_is_rejected(self):
        commission = self.create_broker_commission(
            percentage_rate=None,
        )
        with self.assertRaises(ValidationError):
            commission.full_clean()

    def test_percentage_above_100_is_rejected(self):
        commission = self.create_broker_commission(
            percentage_rate=Decimal("105.00"),
            calculated_amount=Decimal("21000.00"),
        )
        with self.assertRaises(ValidationError):
            commission.full_clean()

    def test_missing_fixed_amount_is_rejected(self):
        commission = self.create_broker_commission(
            calculation_method=Commission.CalculationMethod.FIXED,
            percentage_rate=None,
            fixed_amount=None,
            calculated_amount=Decimal("500.00"),
        )
        with self.assertRaises(ValidationError):
            commission.full_clean()

    def test_fixed_amount_greater_than_calculation_base_is_rejected(self):
        commission = self.create_broker_commission(
            calculation_method=Commission.CalculationMethod.FIXED,
            percentage_rate=None,
            fixed_amount=Decimal("21000.00"),
            calculated_amount=Decimal("21000.00"),
        )
        with self.assertRaises(ValidationError):
            commission.full_clean()

    def test_percentage_commission_with_fixed_amount_is_rejected(self):
        commission = self.create_broker_commission(
            fixed_amount=Decimal("500.00"),
        )
        with self.assertRaises(ValidationError):
            commission.full_clean()

    def test_driver_payer_without_driver_is_rejected(self):
        commission = self.create_broker_commission()
        commission.payer_type = Commission.PayerType.DRIVER
        commission.payer_driver = None

        with self.assertRaises(ValidationError):
            commission.full_clean()


class CommissionInputSerializerTests(TestCase):

    def valid_broker_data(self):
        return {
            "commission_type": "BROKER",
            "calculation_method": "PERCENTAGE",
            "percentage_rate": "5.00",
            "payer_type": "BUSINESS",
            "recipient_type": "BROKER",
            "recipient_name": "Test Broker",
        }

    def test_valid_percentage_commission_input(self):
        serializer = CommissionInputSerializer(
            data=self.valid_broker_data()
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_valid_fixed_commission_input(self):
        data = self.valid_broker_data()

        data["calculation_method"] = "FIXED"
        data.pop("percentage_rate")
        data["fixed_amount"] = "500.00"

        serializer = CommissionInputSerializer(data=data)

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_percentage_above_100_is_rejected(self):
        data = self.valid_broker_data()
        data["percentage_rate"] = "105.00"

        serializer = CommissionInputSerializer(data=data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("percentage_rate", serializer.errors)

    def test_zero_fixed_amount_is_rejected(self):
        data = self.valid_broker_data()

        data["calculation_method"] = "FIXED"
        data.pop("percentage_rate")
        data["fixed_amount"] = "0.00"

        serializer = CommissionInputSerializer(data=data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("fixed_amount", serializer.errors)

    def test_percentage_and_fixed_amount_together_are_rejected(self):
        data = self.valid_broker_data()
        data["fixed_amount"] = "500.00"

        serializer = CommissionInputSerializer(data=data)

        self.assertFalse(serializer.is_valid())

    def test_missing_broker_name_is_rejected(self):
        data = self.valid_broker_data()
        data["recipient_name"] = ""

        serializer = CommissionInputSerializer(data=data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("recipient_name", serializer.errors)

    def test_wrong_recipient_type_for_broker_is_rejected(self):
        data = self.valid_broker_data()
        data["recipient_type"] = "PLATFORM"

        serializer = CommissionInputSerializer(data=data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("recipient_type", serializer.errors)

    def test_platform_commission_input_is_accepted(self):
        data = self.valid_broker_data()
        data["commission_type"] = "PLATFORM"
        data["recipient_type"] = "PLATFORM"
        data.pop("recipient_name")

        serializer = CommissionInputSerializer(data=data)

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_driver_payer_without_driver_id_is_rejected(self):
        data = self.valid_broker_data()
        data["payer_type"] = "DRIVER"

        serializer = CommissionInputSerializer(data=data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("payer_driver", serializer.errors)


    def test_other_payer_without_name_is_rejected(self):
        data = {
        "commission_type": "BROKER",
        "calculation_method": "PERCENTAGE",
        "percentage_rate": "5.00",
        "payer_type": "OTHER",
        "payer_name": "",
        "recipient_type": "BROKER",
        "recipient_name": "ABC Broker",
    }

        serializer = CommissionInputSerializer(data=data)

        self.assertFalse(serializer.is_valid())
        self.assertIn("payer_name", serializer.errors)


    def test_other_payer_with_name_is_accepted(self):
        data = {
        "commission_type": "BROKER",
        "calculation_method": "PERCENTAGE",
        "percentage_rate": "5.00",
        "payer_type": "OTHER",
        "payer_name": "Third-party contractor",
        "recipient_type": "BROKER",
        "recipient_name": "ABC Broker",
    }

        serializer = CommissionInputSerializer(data=data)

        self.assertTrue(
        serializer.is_valid(),
        serializer.errors,
    )
   

class PaymentModelTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            phone_number="+919876543210",
            password="test-password",
        )

        self.business = Business.objects.create(
            owner=self.user,
            business_name="Payment Test Transport",
            phone_number="+919876543210",
        )

        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.user,
            customer_name="Payment Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.DRAFT,
        )

    def create_payment(self, **overrides):
        data = {
            "trip": self.trip,
            "business": self.business,
            "payment_purpose": Payment.PaymentPurpose.CUSTOMER_RENT,
            "amount": Decimal("5000.00"),
            "payment_date": timezone.localdate(),
            "payment_method": Payment.PaymentMethod.UPI,
            "payer_name": "Test Customer",
            "recipient_type": Payment.RecipientType.BUSINESS,
            "received_on_behalf_of_business": False,
            "recorded_by": self.user,
        }

        data.update(overrides)

        return Payment(**data)

    def test_valid_business_payment(self):
        payment = self.create_payment()

        payment.full_clean()

        self.assertEqual(payment.amount, Decimal("5000.00"))
        self.assertEqual(
            payment.payment_purpose,
            Payment.PaymentPurpose.CUSTOMER_RENT,
        )

    def test_zero_payment_amount_is_rejected(self):
        payment = self.create_payment(
            amount=Decimal("0.00"),
        )

        with self.assertRaises(ValidationError):
            payment.full_clean()

    def test_negative_payment_amount_is_rejected(self):
        payment = self.create_payment(
            amount=Decimal("-100.00"),
        )

        with self.assertRaises(ValidationError):
            payment.full_clean()

    def test_driver_recipient_without_driver_is_rejected(self):
        payment = self.create_payment(
            recipient_type=Payment.RecipientType.DRIVER,
        )

        with self.assertRaises(ValidationError):
            payment.full_clean()

    def test_non_driver_recipient_with_driver_is_rejected(self):
        payment = self.create_payment(
            recipient_type=Payment.RecipientType.BUSINESS,
            recipient_driver_id=uuid.uuid4(),
        )

        with self.assertRaises(ValidationError):
            payment.full_clean()

    def test_other_recipient_without_name_is_rejected(self):
        payment = self.create_payment(
            recipient_type=Payment.RecipientType.OTHER,
            recipient_name="",
        )

        with self.assertRaises(ValidationError):
            payment.full_clean()

    def test_other_recipient_with_name_is_accepted(self):
        payment = self.create_payment(
            recipient_type=Payment.RecipientType.OTHER,
            recipient_name="Third Party",
        )

        payment.full_clean()

    def test_business_mismatch_is_rejected(self):
        another_business = Business.objects.create(
            owner=self.user,
            business_name="Another Payment Business",
            phone_number="+919876543211",
        )

        payment = self.create_payment(
            business=another_business,
        )

        with self.assertRaises(ValidationError):
            payment.full_clean()

    def test_business_recipient_cannot_use_driver_receipt_flag(self):
        payment = self.create_payment(
            recipient_type=Payment.RecipientType.BUSINESS,
            received_on_behalf_of_business=True,
        )

        with self.assertRaises(ValidationError):
            payment.full_clean()

    def test_unsupported_payment_purpose_is_rejected(self):
        payment = self.create_payment(
            payment_purpose="OTHER",
        )

        with self.assertRaises(ValidationError):
            payment.full_clean()
     

    def test_valid_refund_is_accepted(self):
        payment = self.create_payment()
        payment.save()

        refund = Refund(
            payment=payment,
            amount=Decimal("2000.00"),
            refund_date=timezone.localdate(),
            refund_method=Payment.PaymentMethod.UPI,
            reason="Partial customer refund",
            recorded_by=self.user,
        )

        refund.save()

        self.assertEqual(refund.amount, Decimal("2000.00"))


    def test_zero_refund_is_rejected(self):
        payment = self.create_payment()
        payment.save()

        refund = Refund(
            payment=payment,
            amount=Decimal("0.00"),
            refund_method=Payment.PaymentMethod.UPI,
            reason="Invalid refund",
            recorded_by=self.user,
        )

        with self.assertRaises(ValidationError):
            refund.full_clean()


    def test_negative_refund_is_rejected(self):
        payment = self.create_payment()
        payment.save()

        refund = Refund(
            payment=payment,
            amount=Decimal("-100.00"),
            refund_method=Payment.PaymentMethod.UPI,
            reason="Invalid refund",
            recorded_by=self.user,
        )

        with self.assertRaises(ValidationError):
            refund.full_clean()


    def test_cumulative_refunds_cannot_exceed_original_payment(self):
        payment = self.create_payment(
            amount=Decimal("5000.00"),
        )
        payment.save()

        first_refund = Refund(
            payment=payment,
            amount=Decimal("3000.00"),
            refund_method=Payment.PaymentMethod.UPI,
            reason="First partial refund",
            recorded_by=self.user,
        )
        first_refund.save()

        second_refund = Refund(
            payment=payment,
            amount=Decimal("2500.00"),
            refund_method=Payment.PaymentMethod.UPI,
            reason="Second partial refund",
            recorded_by=self.user,
        )

        with self.assertRaises(ValidationError):
            second_refund.full_clean()


    def test_multiple_partial_refunds_equal_to_payment_are_allowed(self):
        payment = self.create_payment(
            amount=Decimal("5000.00"),
        )
        payment.save()

        first_refund = Refund(
            payment=payment,
            amount=Decimal("2000.00"),
            refund_method=Payment.PaymentMethod.UPI,
            reason="First refund",
            recorded_by=self.user,
        )
        first_refund.save()

        second_refund = Refund(
            payment=payment,
            amount=Decimal("3000.00"),
            refund_method=Payment.PaymentMethod.CASH,
            reason="Final refund",
            recorded_by=self.user,
        )
        second_refund.save()

        total_refunded = sum(
            refund.amount
            for refund in Refund.objects.filter(payment=payment)
        )

        self.assertEqual(total_refunded, Decimal("5000.00"))


class CustomerPaymentServiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919876543210",
            password="test-password",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Service Test Transport",
            phone_number="+919876543210",
        )

        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="Service Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.DRAFT,
        )

    def payment_data(self, amount):
        return {
            "amount": Decimal(amount),
            "payment_method": Payment.PaymentMethod.CASH,
            "payer_name": "Test Customer",
            "recipient_type": Payment.RecipientType.BUSINESS,
            "received_on_behalf_of_business": False,
        }

    
    def create_active_driver(self):
        driver_user = User.objects.create_user(
            phone_number="+919876543214",
            password="test-password",
        )

        driver = DriverProfile.objects.create(
            user=driver_user,
            full_name="Test Driver",
        )

        reviewer = User.objects.create_superuser(
            phone_number="+919876543215",
            password="test-password",
        )

        for document_type in [
            DriverDocument.DocumentType.DRIVING_LICENCE,
            DriverDocument.DocumentType.AADHAAR,
        ]:
            document = DriverDocument(
                driver=driver,
                document_type=document_type,
                document_file="test_documents/test.pdf",
                verification_status=DriverDocument.VerificationStatus.VERIFIED,
                verified_at=timezone.now(),
                verified_by=reviewer,
            )

            if document_type == DriverDocument.DocumentType.DRIVING_LICENCE:
                document.expiry_date = timezone.localdate() + timedelta(days=365)
                document.licence_classes = ["LMV"]

            document.save()

        DriverBusiness.objects.create(
            business=self.business,
            driver=driver,
            status=DriverBusiness.AssociationStatus.ACTIVE,
            join_date=timezone.localdate(),
            approved_by=self.owner,
            approved_at=timezone.now(),
        )

        return driver

    
    def test_multiple_partial_payments_reduce_outstanding(self):
        create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data=self.payment_data("5000.00"),
        )

        create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data=self.payment_data("7000.00"),
        )

        self.assertEqual(
            get_eligible_business_collections(trip=self.trip),
            Decimal("12000.00"),
        )

        self.assertEqual(
            get_customer_outstanding(trip=self.trip),
            Decimal("8000.00"),
        )

    def test_exact_payment_clears_outstanding(self):
        create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data=self.payment_data("20000.00"),
        )

        self.assertEqual(
            get_customer_outstanding(trip=self.trip),
            Decimal("0.00"),
        )

    def test_payment_greater_than_outstanding_is_rejected(self):
        create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data=self.payment_data("15000.00"),
        )

        with self.assertRaises(ValidationError):
            create_customer_payment(
                owner=self.owner,
                trip_id=self.trip.id,
                payment_data=self.payment_data("6000.00"),
            )

        # The rejected payment must not be saved.
        self.assertEqual(Payment.objects.filter(trip=self.trip).count(), 1)

        self.assertEqual(
            get_customer_outstanding(trip=self.trip),
            Decimal("5000.00"),
        )

    def test_another_owner_cannot_record_payment(self):
        another_owner = User.objects.create_user(
            phone_number="+919876543211",
            password="test-password",
        )

        with self.assertRaises(ValidationError):
            create_customer_payment(
                owner=another_owner,
                trip_id=self.trip.id,
                payment_data=self.payment_data("5000.00"),
            )

        self.assertEqual(Payment.objects.filter(trip=self.trip).count(), 0)

    def test_cancelled_trip_rejects_new_payment(self):
        self.trip.status = Trip.Status.CANCELLED
        self.trip.save()

        with self.assertRaises(ValidationError):
            create_customer_payment(
                owner=self.owner,
                trip_id=self.trip.id,
                payment_data=self.payment_data("5000.00"),
            )

        self.assertEqual(Payment.objects.filter(trip=self.trip).count(), 0)

    def test_client_cannot_override_business_or_recorded_by(self):
        another_owner = User.objects.create_user(
            phone_number="+919876543212",
            password="test-password",
        )

        another_business = Business.objects.create(
            owner=another_owner,
            business_name="Another Business",
            phone_number="+919876543213",
        )

        data = self.payment_data("5000.00")
        data["business"] = another_business
        data["recorded_by"] = another_owner

        payment = create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data=data,
        )

        self.assertEqual(payment.business, self.business)
        self.assertEqual(payment.recorded_by, self.owner)

    
    
    def test_independent_driver_receipt_is_excluded_from_business_collections(self):
        driver = self.create_active_driver()

        data = {
            "amount": Decimal("5000.00"),
            "payment_method": Payment.PaymentMethod.CASH,
            "payer_name": "Test Customer",
            "recipient_type": Payment.RecipientType.DRIVER,
            "recipient_driver": driver,
            "received_on_behalf_of_business": False,
        }

        create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data=data,
        )

        self.assertEqual(
            get_eligible_business_collections(trip=self.trip),
            Decimal("0.00"),
        )

        self.assertEqual(
            get_customer_outstanding(trip=self.trip),
            Decimal("20000.00"),
        )


    def test_driver_receipt_on_behalf_of_business_is_included(self):
        driver = self.create_active_driver()

        data = {
            "amount": Decimal("5000.00"),
            "payment_method": Payment.PaymentMethod.CASH,
            "payer_name": "Test Customer",
            "recipient_type": Payment.RecipientType.DRIVER,
            "recipient_driver": driver,
            "received_on_behalf_of_business": True,
        }

        create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data=data,
        )

        self.assertEqual(
            get_eligible_business_collections(trip=self.trip),
            Decimal("5000.00"),
        )

        self.assertEqual(
            get_customer_outstanding(trip=self.trip),
            Decimal("15000.00"),
        )
        
    def create_business_payment(self, amount="5000.00"):
        return create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data=self.payment_data(amount),
        )

    def refund_data(self, amount):
        return {
            "amount": Decimal(amount),
            "refund_method": Payment.PaymentMethod.UPI,
            "reason": "Customer refund",
        }

    def test_partial_refund_is_created_successfully(self):
        payment = self.create_business_payment()

        refund = create_customer_refund(
            owner=self.owner,
            payment_id=payment.id,
            refund_data=self.refund_data("2000.00"),
        )

        self.assertEqual(refund.amount, Decimal("2000.00"))
        self.assertEqual(refund.payment, payment)
        self.assertEqual(refund.recorded_by, self.owner)

    def test_full_refund_is_created_successfully(self):
        payment = self.create_business_payment()

        refund = create_customer_refund(
            owner=self.owner,
            payment_id=payment.id,
            refund_data=self.refund_data("5000.00"),
        )

        self.assertEqual(refund.amount, payment.amount)

    def test_refund_greater_than_remaining_amount_is_rejected(self):
        payment = self.create_business_payment()

        create_customer_refund(
            owner=self.owner,
            payment_id=payment.id,
            refund_data=self.refund_data("3000.00"),
        )

        with self.assertRaises(ValidationError):
            create_customer_refund(
                owner=self.owner,
                payment_id=payment.id,
                refund_data=self.refund_data("2500.00"),
            )

        self.assertEqual(
            Refund.objects.filter(payment=payment).count(),
            1,
        )

    def test_another_owner_cannot_refund_payment(self):
        payment = self.create_business_payment()

        another_owner = User.objects.create_user(
            phone_number="+919876543216",
            password="test-password",
        )

        with self.assertRaises(ValidationError):
            create_customer_refund(
                owner=another_owner,
                payment_id=payment.id,
                refund_data=self.refund_data("1000.00"),
            )

        self.assertEqual(
            Refund.objects.filter(payment=payment).count(),
            0,
        )

    def test_independent_driver_payment_cannot_be_refunded_as_business_collection(self):
        driver = self.create_active_driver()

        payment = create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data={
                "amount": Decimal("5000.00"),
                "payment_method": Payment.PaymentMethod.CASH,
                "payer_name": "Test Customer",
                "recipient_type": Payment.RecipientType.DRIVER,
                "recipient_driver": driver,
                "received_on_behalf_of_business": False,
            },
        )

        with self.assertRaises(ValidationError):
            create_customer_refund(
                owner=self.owner,
                payment_id=payment.id,
                refund_data=self.refund_data("1000.00"),
            )

    def test_refund_reduces_eligible_business_collections(self):
        payment = self.create_business_payment("5000.00")

        create_customer_refund(
            owner=self.owner,
            payment_id=payment.id,
            refund_data=self.refund_data("2000.00"),
        )

        self.assertEqual(
            get_eligible_business_collections(trip=self.trip),
            Decimal("3000.00"),
        )

    def test_refund_increases_customer_outstanding(self):
        payment = self.create_business_payment("5000.00")

        self.assertEqual(
            get_customer_outstanding(trip=self.trip),
            Decimal("15000.00"),
        )

        create_customer_refund(
            owner=self.owner,
            payment_id=payment.id,
            refund_data=self.refund_data("2000.00"),
        )

        self.assertEqual(
            get_customer_outstanding(trip=self.trip),
            Decimal("17000.00"),
        )
        

class DriverPaymentModelTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919876543210",
            password="test-password",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Driver Payment Transport",
            phone_number="+919876543210",
        )

        driver_user = User.objects.create_user(
            phone_number="+919876543211",
            password="test-password",
        )

        self.driver = DriverProfile.objects.create(
            user=driver_user,
            full_name="Test Hired Driver",
        )

        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            driver=self.driver,
            customer_name="Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.DRAFT,
        )

    def create_driver_payment(self, **overrides):
        data = {
            "trip": self.trip,
            "business": self.business,
            "driver": self.driver,
            "version": 1,
            "agreed_amount": Decimal("12000.00"),
            "status": DriverPayment.Status.ACTIVE,
            "created_by": self.owner,
        }

        data.update(overrides)

        return DriverPayment(**data)

    def test_valid_driver_payment_is_accepted(self):
        arrangement = self.create_driver_payment()

        arrangement.full_clean()

        self.assertEqual(
            arrangement.agreed_amount,
            Decimal("12000.00"),
        )

    def test_zero_agreed_amount_is_rejected(self):
        arrangement = self.create_driver_payment(
            agreed_amount=Decimal("0.00"),
        )

        with self.assertRaises(ValidationError):
            arrangement.full_clean()

    def test_negative_agreed_amount_is_rejected(self):
        arrangement = self.create_driver_payment(
            agreed_amount=Decimal("-100.00"),
        )

        with self.assertRaises(ValidationError):
            arrangement.full_clean()

    def test_driver_mismatch_is_rejected(self):
        another_user = User.objects.create_user(
            phone_number="+919876543212",
            password="test-password",
        )

        another_driver = DriverProfile.objects.create(
            user=another_user,
            full_name="Another Driver",
        )

        arrangement = self.create_driver_payment(
            driver=another_driver,
        )

        with self.assertRaises(ValidationError):
            arrangement.full_clean()

    def test_business_mismatch_is_rejected(self):
        another_business = Business.objects.create(
            owner=self.owner,
            business_name="Another Transport",
            phone_number="+919876543213",
        )

        arrangement = self.create_driver_payment(
            business=another_business,
        )

        with self.assertRaises(ValidationError):
            arrangement.full_clean()

    def test_multiple_partial_payments_are_accepted(self):
        arrangement = self.create_driver_payment()
        arrangement.save()

        first_payment = DriverPaymentTransaction(
            driver_payment=arrangement,
            amount=Decimal("3000.00"),
            payment_method=Payment.PaymentMethod.CASH,
            recorded_by=self.owner,
        )
        first_payment.save()

        second_payment = DriverPaymentTransaction(
            driver_payment=arrangement,
            amount=Decimal("4000.00"),
            payment_method=Payment.PaymentMethod.UPI,
            recorded_by=self.owner,
        )
        second_payment.save()

        total_paid = sum(
            transaction.amount
            for transaction in arrangement.transactions.all()
        )

        self.assertEqual(total_paid, Decimal("7000.00"))

        remaining = arrangement.agreed_amount - total_paid

        self.assertEqual(remaining, Decimal("5000.00"))

    def test_payment_exceeding_remaining_amount_is_rejected(self):
        arrangement = self.create_driver_payment()
        arrangement.save()

        DriverPaymentTransaction.objects.create(
            driver_payment=arrangement,
            amount=Decimal("7000.00"),
            payment_method=Payment.PaymentMethod.CASH,
            recorded_by=self.owner,
        )

        excessive_payment = DriverPaymentTransaction(
            driver_payment=arrangement,
            amount=Decimal("6000.00"),
            payment_method=Payment.PaymentMethod.UPI,
            recorded_by=self.owner,
        )

        with self.assertRaises(ValidationError):
            excessive_payment.save()

    def test_zero_transaction_amount_is_rejected(self):
        arrangement = self.create_driver_payment()
        arrangement.save()

        payment = DriverPaymentTransaction(
            driver_payment=arrangement,
            amount=Decimal("0.00"),
            payment_method=Payment.PaymentMethod.CASH,
            recorded_by=self.owner,
        )

        with self.assertRaises(ValidationError):
            payment.save()

    def test_agreed_amount_cannot_be_changed(self):
        arrangement = self.create_driver_payment()
        arrangement.save()

        arrangement.agreed_amount = Decimal("15000.00")

        with self.assertRaises(ValidationError):
            arrangement.save()

        arrangement.refresh_from_db()
        self.assertEqual(
            arrangement.agreed_amount,
            Decimal("12000.00"),
        )

    def test_version_cannot_be_changed(self):
        arrangement = self.create_driver_payment()
        arrangement.save()

        arrangement.version = 2

        with self.assertRaises(ValidationError):
            arrangement.save()

        arrangement.refresh_from_db()
        self.assertEqual(arrangement.version, 1)

    def test_driver_cannot_be_changed(self):
        arrangement = self.create_driver_payment()
        arrangement.save()

        another_user = User.objects.create_user(
            phone_number="+919876543219",
            password="test-password",
        )
        another_driver = DriverProfile.objects.create(
            user=another_user,
            full_name="Another Driver",
        )

        arrangement.driver = another_driver

        with self.assertRaises(ValidationError):
            arrangement.save()

        arrangement.refresh_from_db()
        self.assertEqual(arrangement.driver, self.driver)

    def test_active_arrangement_can_be_superseded(self):
        arrangement = self.create_driver_payment()
        arrangement.save()

        arrangement.status = DriverPayment.Status.SUPERSEDED
        arrangement.save(update_fields=["status"])

        arrangement.refresh_from_db()
        self.assertEqual(
            arrangement.status,
            DriverPayment.Status.SUPERSEDED,
        )

    def test_superseded_arrangement_cannot_be_reactivated(self):
        arrangement = self.create_driver_payment()
        arrangement.save()

        arrangement.status = DriverPayment.Status.SUPERSEDED
        arrangement.save(update_fields=["status"])

        arrangement.status = DriverPayment.Status.ACTIVE

        with self.assertRaises(ValidationError):
            arrangement.save(update_fields=["status"])

        arrangement.refresh_from_db()
        self.assertEqual(
            arrangement.status,
            DriverPayment.Status.SUPERSEDED,
        )

    def test_driver_payment_arrangement_cannot_be_deleted(self):
        arrangement = self.create_driver_payment()
        arrangement.save()

        with self.assertRaises(ValidationError):
            arrangement.delete()

        self.assertTrue(
            DriverPayment.objects.filter(
                id=arrangement.id
            ).exists()
        )



class DriverPaymentServiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919876543210",
            password="test-password",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Driver Service Transport",
            phone_number="+919876543210",
        )

        driver_user = User.objects.create_user(
            phone_number="+919876543211",
            password="test-password",
        )

        self.driver = DriverProfile.objects.create(
            user=driver_user,
            full_name="Service Test Driver",
        )

        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            driver=self.driver,
            customer_name="Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.DRAFT,
        )

        self.arrangement = DriverPayment.objects.create(
            trip=self.trip,
            business=self.business,
            driver=self.driver,
            version=1,
            agreed_amount=Decimal("12000.00"),
            status=DriverPayment.Status.ACTIVE,
            created_by=self.owner,
        )

    def payment_data(self, amount):
        return {
            "amount": Decimal(amount),
            "payment_method": Payment.PaymentMethod.CASH,
        }

    def test_partial_driver_payment_is_created(self):
        payment = create_driver_payment_transaction(
            owner=self.owner,
            driver_payment_id=self.arrangement.id,
            payment_data=self.payment_data("3000.00"),
        )

        self.assertEqual(
            payment.amount,
            Decimal("3000.00"),
        )

        self.assertEqual(
            payment.driver_payment,
            self.arrangement,
        )

        self.assertEqual(
            payment.recorded_by,
            self.owner,
        )

    def test_full_driver_payment_is_accepted(self):
        payment = create_driver_payment_transaction(
            owner=self.owner,
            driver_payment_id=self.arrangement.id,
            payment_data=self.payment_data("12000.00"),
        )

        self.assertEqual(
            payment.amount,
            Decimal("12000.00"),
        )

        summary = get_driver_payment_summary(
            driver_payment=self.arrangement
        )

        self.assertEqual(
            summary["remaining_payable"],
            Decimal("0.00"),
        )

    def test_payment_greater_than_remaining_payable_is_rejected(self):
        create_driver_payment_transaction(
            owner=self.owner,
            driver_payment_id=self.arrangement.id,
            payment_data=self.payment_data("7000.00"),
        )

        with self.assertRaises(ValidationError):
            create_driver_payment_transaction(
                owner=self.owner,
                driver_payment_id=self.arrangement.id,
                payment_data=self.payment_data("6000.00"),
            )

        self.assertEqual(
            DriverPaymentTransaction.objects.filter(
                driver_payment=self.arrangement
            ).count(),
            1,
        )

    def test_superseded_arrangement_rejects_new_payment(self):
        self.arrangement.status = DriverPayment.Status.SUPERSEDED
        self.arrangement.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            create_driver_payment_transaction(
                owner=self.owner,
                driver_payment_id=self.arrangement.id,
                payment_data=self.payment_data("3000.00"),
            )

        self.assertEqual(
            DriverPaymentTransaction.objects.filter(
                driver_payment=self.arrangement
            ).count(),
            0,
        )

    def test_another_owner_cannot_record_driver_payment(self):
        another_owner = User.objects.create_user(
            phone_number="+919876543212",
            password="test-password",
        )

        with self.assertRaises(ValidationError):
            create_driver_payment_transaction(
                owner=another_owner,
                driver_payment_id=self.arrangement.id,
                payment_data=self.payment_data("3000.00"),
            )

        self.assertEqual(
            DriverPaymentTransaction.objects.filter(
                driver_payment=self.arrangement
            ).count(),
            0,
        )

    def test_driver_payment_summary_updates_after_partial_payments(self):
        create_driver_payment_transaction(
            owner=self.owner,
            driver_payment_id=self.arrangement.id,
            payment_data=self.payment_data("3000.00"),
        )

        create_driver_payment_transaction(
            owner=self.owner,
            driver_payment_id=self.arrangement.id,
            payment_data=self.payment_data("4000.00"),
        )

        summary = get_driver_payment_summary(
            driver_payment=self.arrangement
        )

        self.assertEqual(
            summary["agreed_amount"],
            Decimal("12000.00"),
        )

        self.assertEqual(
            summary["total_paid"],
            Decimal("7000.00"),
        )

        self.assertEqual(
            summary["remaining_payable"],
            Decimal("5000.00"),
        )



class SettlementServiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919876543210",
            password="test-password",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Settlement Test Transport",
            phone_number="+919876543210",
        )

        driver_user = User.objects.create_user(
            phone_number="+919876543211",
            password="test-password",
        )

        self.driver = DriverProfile.objects.create(
            user=driver_user,
            full_name="Settlement Test Driver",
        )

        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            driver=self.driver,
            customer_name="Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.DRAFT,
        )

        self.driver_arrangement = DriverPayment.objects.create(
            trip=self.trip,
            business=self.business,
            driver=self.driver,
            version=1,
            agreed_amount=Decimal("12000.00"),
            status=DriverPayment.Status.ACTIVE,
            created_by=self.owner,
        )

    def create_customer_payment(self):
        return create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data={
                "amount": Decimal("5000.00"),
                "payment_method": Payment.PaymentMethod.CASH,
                "payer_name": "Test Customer",
                "recipient_type": Payment.RecipientType.BUSINESS,
                "received_on_behalf_of_business": False,
            },
        )

    def create_driver_transaction(self):
        return create_driver_payment_transaction(
            owner=self.owner,
            driver_payment_id=self.driver_arrangement.id,
            payment_data={
                "amount": Decimal("3000.00"),
                "payment_method": Payment.PaymentMethod.CASH,
            },
        )

    def test_customer_payment_can_be_settled(self):
        payment = self.create_customer_payment()

        settlement = create_settlement(
            owner=self.owner,
            transaction_type="CUSTOMER_PAYMENT",
            transaction_id=payment.id,
        )

        self.assertEqual(settlement.payment, payment)
        self.assertEqual(settlement.trip, self.trip)
        self.assertEqual(settlement.business, self.business)
        self.assertEqual(settlement.recorded_by, self.owner)
        self.assertIsNone(settlement.driver_payment_transaction)

    def test_driver_payment_transaction_can_be_settled(self):
        driver_transaction = self.create_driver_transaction()

        settlement = create_settlement(
            owner=self.owner,
            transaction_type="DRIVER_PAYMENT",
            transaction_id=driver_transaction.id,
        )

        self.assertEqual(
            settlement.driver_payment_transaction,
            driver_transaction,
        )
        self.assertEqual(settlement.trip, self.trip)
        self.assertEqual(settlement.business, self.business)
        self.assertEqual(settlement.recorded_by, self.owner)
        self.assertIsNone(settlement.payment)

    def test_customer_payment_cannot_be_settled_twice(self):
        payment = self.create_customer_payment()

        create_settlement(
            owner=self.owner,
            transaction_type="CUSTOMER_PAYMENT",
            transaction_id=payment.id,
        )

        with self.assertRaises(ValidationError):
            create_settlement(
                owner=self.owner,
                transaction_type="CUSTOMER_PAYMENT",
                transaction_id=payment.id,
            )

        self.assertEqual(
            Settlement.objects.filter(payment=payment).count(),
            1,
        )

    def test_driver_transaction_cannot_be_settled_twice(self):
        driver_transaction = self.create_driver_transaction()

        create_settlement(
            owner=self.owner,
            transaction_type="DRIVER_PAYMENT",
            transaction_id=driver_transaction.id,
        )

        with self.assertRaises(ValidationError):
            create_settlement(
                owner=self.owner,
                transaction_type="DRIVER_PAYMENT",
                transaction_id=driver_transaction.id,
            )

        self.assertEqual(
            Settlement.objects.filter(
                driver_payment_transaction=driver_transaction
            ).count(),
            1,
        )

    def test_another_owner_cannot_settle_customer_payment(self):
        payment = self.create_customer_payment()

        another_owner = User.objects.create_user(
            phone_number="+919876543212",
            password="test-password",
        )

        with self.assertRaises(ValidationError):
            create_settlement(
                owner=another_owner,
                transaction_type="CUSTOMER_PAYMENT",
                transaction_id=payment.id,
            )

        self.assertEqual(
            Settlement.objects.filter(payment=payment).count(),
            0,
        )

    def test_invalid_transaction_type_is_rejected(self):
        with self.assertRaises(ValidationError):
            create_settlement(
                owner=self.owner,
                transaction_type="INVALID",
                transaction_id=uuid.uuid4(),
            )

        self.assertEqual(Settlement.objects.count(), 0)

    def test_settlement_cannot_be_edited(self):
        payment = self.create_customer_payment()

        settlement = create_settlement(
            owner=self.owner,
            transaction_type="CUSTOMER_PAYMENT",
            transaction_id=payment.id,
        )

        settlement.reference = "CHANGED-REFERENCE"

        with self.assertRaises(ValidationError):
            settlement.save()

    def test_settlement_cannot_be_deleted(self):
        payment = self.create_customer_payment()

        settlement = create_settlement(
            owner=self.owner,
            transaction_type="CUSTOMER_PAYMENT",
            transaction_id=payment.id,
        )

        with self.assertRaises(ValidationError):
            settlement.delete()

        self.assertTrue(
            Settlement.objects.filter(id=settlement.id).exists()
        )



class FinancialSummaryServiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919876543210",
            password="test-password",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Financial Summary Transport",
            phone_number="+919876543210",
        )

        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="Summary Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.COMPLETED,
        )

    def create_commission(
        self,
        commission_type,
        amount,
        status=Commission.Status.EARNED,
    ):
        is_broker = (
            commission_type == Commission.CommissionType.BROKER
        )

        return Commission.objects.create(
            trip=self.trip,
            business=self.business,
            commission_type=commission_type,
            calculation_method=Commission.CalculationMethod.FIXED,
            percentage_rate=None,
            fixed_amount=Decimal(amount),
            calculation_base=Decimal("20000.00"),
            calculated_amount=Decimal(amount),
            payer_type=Commission.PayerType.BUSINESS,
            recipient_type=(
                Commission.RecipientType.BROKER
                if is_broker
                else Commission.RecipientType.PLATFORM
            ),
            recipient_name="Test Broker" if is_broker else "",
            status=status,
            earned_at=(
                timezone.now()
                if status == Commission.Status.EARNED
                else None
            ),
            created_by=self.owner,
        )

    @patch(
        "financials.services.get_total_approved_trip_expenses",
        return_value=Decimal("2000.00"),
    )
    def test_completed_trip_calculates_net_profit(self, expense_mock):
        driver_user = User.objects.create_user(
            phone_number="+919876543211",
            password="test-password",
        )

        driver = DriverProfile.objects.create(
            user=driver_user,
            full_name="Summary Test Driver",
        )

        self.trip.driver = driver
        self.trip.save()

        DriverPayment.objects.create(
            trip=self.trip,
            business=self.business,
            driver=driver,
            version=1,
            agreed_amount=Decimal("12000.00"),
            status=DriverPayment.Status.ACTIVE,
            created_by=self.owner,
        )

        self.create_commission(
            Commission.CommissionType.BROKER,
            "1000.00",
        )

        self.create_commission(
            Commission.CommissionType.PLATFORM,
            "100.00",
        )

        # Pending commission must not be included in profit.
        # Use a different commission type only if your model allows
        # another record of that type; uniqueness is per trip/type.
        summary = get_trip_financial_summary(trip=self.trip)

        self.assertEqual(
            summary["customer"]["agreed_rent"],
            Decimal("20000.00"),
        )

        self.assertEqual(
            summary["driver"]["agreed_compensation"],
            Decimal("12000.00"),
        )

        self.assertEqual(
            summary["commissions"]["total_business_commission_cost"],
            Decimal("1100.00"),
        )

        self.assertEqual(
            summary["expenses"]["approved_total"],
            Decimal("2000.00"),
        )

        self.assertEqual(
            summary["profitability"]["net_profit"],
            Decimal("4900.00"),
        )

        expense_mock.assert_called_once_with(trip=self.trip)

    @patch(
        "financials.services.get_total_approved_trip_expenses",
        return_value=Decimal("500.00"),
    )
    def test_owner_driver_trip_has_no_separate_driver_payable(
        self,
        expense_mock,
    ):
        summary = get_trip_financial_summary(trip=self.trip)

        self.assertEqual(
            summary["driver"]["agreed_compensation"],
            Decimal("0.00"),
        )

        self.assertEqual(
            summary["driver"]["remaining_payable"],
            Decimal("0.00"),
        )

        self.assertEqual(
            summary["profitability"]["net_profit"],
            Decimal("19500.00"),
        )

    @patch(
        "financials.services.get_total_approved_trip_expenses",
        return_value=Decimal("1500.00"),
    )
    def test_cancelled_trip_does_not_show_normal_rent_outstanding(
        self,
        expense_mock,
    ):
        self.trip.status = Trip.Status.CANCELLED
        self.trip.save()

        summary = get_trip_financial_summary(trip=self.trip)

        self.assertIsNone(
            summary["customer"]["outstanding"]
        )

        self.assertIsNone(
            summary["profitability"]["net_profit"]
        )

        self.assertEqual(
            summary["cancellation_impact"]["approved_expenses"],
            Decimal("1500.00"),
        )
   
    @patch(
        "financials.services.get_total_approved_trip_expenses",
        return_value=Decimal("0.00"),
    )
    def test_in_progress_trip_does_not_show_final_profit(
        self,
        expense_mock,
    ):
        # Use a direct database update to isolate the summary test.
        # The Trip model's save() validation requires vehicle and
        # driver for an IN_PROGRESS trip.
        Trip.objects.filter(pk=self.trip.pk).update(
            status=Trip.Status.IN_PROGRESS
        )
        self.trip.refresh_from_db()

        summary = get_trip_financial_summary(trip=self.trip)

        self.assertIsNone(
            summary["profitability"]["net_profit"]
        )

    @patch(
        "financials.services.get_total_approved_trip_expenses",
        return_value=Decimal("2000.00"),
    )
    def test_customer_refund_reduces_recognized_revenue_and_profit(
        self, expense_mock
    ):
        payment = create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data={
                "amount": Decimal("5000.00"),
                "payment_method": Payment.PaymentMethod.UPI,
                "payer_name": "Summary Test Customer",
                "recipient_type": Payment.RecipientType.BUSINESS,
                "received_on_behalf_of_business": False,
            },
        )

        create_customer_refund(
            owner=self.owner,
            payment_id=payment.id,
            refund_data={
                "amount": Decimal("2000.00"),
                "refund_method": Payment.PaymentMethod.UPI,
                "reason": "Customer rent refund",
            },
        )

        driver_user = User.objects.create_user(
            phone_number="+919876543211",
            password="test-password",
        )

        driver = DriverProfile.objects.create(
            user=driver_user,
            full_name="Summary Refund Driver",
        )

        self.trip.driver = driver
        self.trip.save()

        DriverPayment.objects.create(
            trip=self.trip,
            business=self.business,
            driver=driver,
            version=1,
            agreed_amount=Decimal("12000.00"),
            status=DriverPayment.Status.ACTIVE,
            created_by=self.owner,
        )

        summary = get_trip_financial_summary(trip=self.trip)

        self.assertEqual(
            summary["customer"]["recognized_revenue"],
            Decimal("18000.00"),
        )

        self.assertEqual(
            summary["customer"]["total_refunds"],
            Decimal("2000.00"),
        )

        self.assertEqual(
            summary["profitability"]["net_profit"],
            Decimal("4000.00"),
        )

    @patch(
        "financials.services.get_total_approved_trip_expenses",
        return_value=Decimal("1000.00"),
    )
    def test_unfinished_trip_shows_driver_compensation_as_commitment(
        self, expense_mock
    ):
        Trip.objects.filter(pk=self.trip.pk).update(
            status=Trip.Status.ASSIGNED
        )

        driver_user = User.objects.create_user(
            phone_number="+919876543212",
            password="test-password",
        )

        driver = DriverProfile.objects.create(
            user=driver_user,
            full_name="Commitment Test Driver",
        )

        Trip.objects.filter(pk=self.trip.pk).update(
            driver=driver
        )
        self.trip.refresh_from_db()

        arrangement = DriverPayment.objects.create(
            trip=self.trip,
            business=self.business,
            driver=driver,
            version=1,
            agreed_amount=Decimal("12000.00"),
            status=DriverPayment.Status.ACTIVE,
            created_by=self.owner,
        )

        DriverPaymentTransaction.objects.create(
            driver_payment=arrangement,
            amount=Decimal("3000.00"),
            payment_method=Payment.PaymentMethod.CASH,
            recorded_by=self.owner,
        )

        summary = get_trip_financial_summary(trip=self.trip)

        self.assertEqual(
            summary["driver"]["committed_compensation"],
            Decimal("12000.00"),
        )

        self.assertEqual(
            summary["driver"]["recognized_driver_cost"],
            Decimal("0.00"),
        )

        self.assertEqual(
            summary["driver"]["paid_under_active_arrangement"],
            Decimal("3000.00"),
        )

        self.assertEqual(
            summary["profitability"]["total_trip_cost"],
            Decimal("1000.00"),
        )

        self.assertIsNone(
            summary["profitability"]["net_profit"]
        )



class FinancialAdjustmentServiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919876543210",
            password="test-password",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Adjustment Test Transport",
            phone_number="+919876543210",
        )

        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="Adjustment Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.DRAFT,
        )

        self.commission = Commission.objects.create(
            trip=self.trip,
            business=self.business,
            commission_type=Commission.CommissionType.BROKER,
            calculation_method=Commission.CalculationMethod.FIXED,
            percentage_rate=None,
            fixed_amount=Decimal("1000.00"),
            calculation_base=Decimal("20000.00"),
            calculated_amount=Decimal("1000.00"),
            payer_type=Commission.PayerType.BUSINESS,
            recipient_type=Commission.RecipientType.BROKER,
            recipient_name="Test Broker",
            status=Commission.Status.EARNED,
            earned_at=timezone.now(),
            created_by=self.owner,
        )

    # RENT ADJUSTMENT TESTS

    def test_rent_can_be_increased(self):
        adjustment = create_rent_adjustment(
            owner=self.owner,
            trip_id=self.trip.id,
            amount_delta=Decimal("1000.00"),
            reason="Additional agreed charges",
        )

        self.assertEqual(
            adjustment.amount_delta,
            Decimal("1000.00"),
        )

        self.assertEqual(
            FinancialAdjustment.objects.filter(
                trip=self.trip,
                adjustment_type=(
                    FinancialAdjustment.AdjustmentType.RENT_CORRECTION
                ),
            ).count(),
            1,
        )

        # Original rent must remain unchanged.
        self.trip.refresh_from_db()
        self.assertEqual(
            self.trip.agreed_rent,
            Decimal("20000.00"),
        )

    def test_rent_can_be_decreased(self):
        adjustment = create_rent_adjustment(
            owner=self.owner,
            trip_id=self.trip.id,
            amount_delta=Decimal("-3000.00"),
            reason="Customer-approved rent reduction",
        )

        self.assertEqual(
            adjustment.amount_delta,
            Decimal("-3000.00"),
        )

    def test_rent_cannot_be_adjusted_below_zero(self):
        with self.assertRaises(ValidationError):
            create_rent_adjustment(
                owner=self.owner,
                trip_id=self.trip.id,
                amount_delta=Decimal("-21000.00"),
                reason="Invalid rent reduction",
            )

        self.assertEqual(
            FinancialAdjustment.objects.count(),
            0,
        )

    def test_another_owner_cannot_adjust_rent(self):
        another_owner = User.objects.create_user(
            phone_number="+919876543212",
            password="test-password",
        )

        with self.assertRaises(ValidationError):
            create_rent_adjustment(
                owner=another_owner,
                trip_id=self.trip.id,
                amount_delta=Decimal("500.00"),
                reason="Unauthorized adjustment",
            )

        self.assertEqual(
            FinancialAdjustment.objects.count(),
            0,
        )

    # COMMISSION ADJUSTMENT TESTS

    def test_commission_can_be_increased(self):
        adjustment = create_commission_adjustment(
            owner=self.owner,
            commission_id=self.commission.id,
            amount_delta=Decimal("200.00"),
            reason="Additional broker charge",
        )

        self.assertEqual(
            adjustment.amount_delta,
            Decimal("200.00"),
        )

        self.assertEqual(
            adjustment.commission,
            self.commission,
        )

    def test_commission_can_be_decreased(self):
        adjustment = create_commission_adjustment(
            owner=self.owner,
            commission_id=self.commission.id,
            amount_delta=Decimal("-300.00"),
            reason="Broker discount",
        )

        self.assertEqual(
            adjustment.amount_delta,
            Decimal("-300.00"),
        )

    def test_commission_cannot_be_adjusted_below_zero(self):
        with self.assertRaises(ValidationError):
            create_commission_adjustment(
                owner=self.owner,
                commission_id=self.commission.id,
                amount_delta=Decimal("-1100.00"),
                reason="Invalid commission reduction",
            )

        self.assertEqual(
            FinancialAdjustment.objects.count(),
            0,
        )

    def test_another_owner_cannot_adjust_commission(self):
        another_owner = User.objects.create_user(
            phone_number="+919876543213",
            password="test-password",
        )

        with self.assertRaises(ValidationError):
            create_commission_adjustment(
                owner=another_owner,
                commission_id=self.commission.id,
                amount_delta=Decimal("100.00"),
                reason="Unauthorized commission adjustment",
            )

        self.assertEqual(
            FinancialAdjustment.objects.count(),
            0,
        )

    # IMMUTABILITY TESTS

    def test_adjustment_cannot_be_edited(self):
        adjustment = create_rent_adjustment(
            owner=self.owner,
            trip_id=self.trip.id,
            amount_delta=Decimal("500.00"),
            reason="Original correction",
        )

        adjustment.reason = "Changed correction"

        with self.assertRaises(ValidationError):
            adjustment.save()

    def test_adjustment_cannot_be_deleted(self):
        adjustment = create_rent_adjustment(
            owner=self.owner,
            trip_id=self.trip.id,
            amount_delta=Decimal("500.00"),
            reason="Permanent correction",
        )

        with self.assertRaises(ValidationError):
            adjustment.delete()

        self.assertTrue(
            FinancialAdjustment.objects.filter(
                id=adjustment.id
            ).exists()
        )
    def test_rent_adjustment_changes_adjusted_rent(self):
        create_rent_adjustment(
            owner=self.owner,
            trip_id=self.trip.id,
            amount_delta=Decimal("2000.00"),
            reason="Additional agreed charges",
        )

        self.assertEqual(
            get_adjusted_trip_rent(trip=self.trip),
            Decimal("22000.00"),
        )

    def test_commission_adjustment_changes_adjusted_amount(self):
        create_commission_adjustment(
            owner=self.owner,
            commission_id=self.commission.id,
            amount_delta=Decimal("250.00"),
            reason="Additional broker charge",
        )

        self.assertEqual(
            get_adjusted_commission_amount(
                commission=self.commission
            ),
            Decimal("1250.00"),
        )

    def test_rent_adjustment_creates_audit_record(self):
        adjustment = create_rent_adjustment(
            owner=self.owner,
            trip_id=self.trip.id,
            amount_delta=Decimal("500.00"),
            reason="Rent correction",
        )

        audit = FinancialAuditLog.objects.get(
            target_id=adjustment.id,
            target_type=FinancialAuditLog.TargetType.FINANCIAL_ADJUSTMENT,
        )

        self.assertEqual(
            audit.action,
            FinancialAuditLog.Action.RENT_ADJUSTMENT_CREATED,
        )
        self.assertEqual(audit.actor, self.owner)
        self.assertEqual(audit.trip, self.trip)

    def test_commission_adjustment_creates_audit_record(self):
        adjustment = create_commission_adjustment(
            owner=self.owner,
            commission_id=self.commission.id,
            amount_delta=Decimal("100.00"),
            reason="Commission correction",
        )

        self.assertTrue(
            FinancialAuditLog.objects.filter(
                target_id=adjustment.id,
                action=(
                    FinancialAuditLog.Action.COMMISSION_ADJUSTMENT_CREATED
                ),
            ).exists()
        )
        
class FinancialAuditLogTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919876543219",
            password="test-password",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Audit Test Transport",
            phone_number="+919876543219",
        )

        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="Audit Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.DRAFT,
        )

        self.audit = FinancialAuditLog.objects.create(
            business=self.business,
            trip=self.trip,
            actor=self.owner,
            action=FinancialAuditLog.Action.RENT_ADJUSTMENT_CREATED,
            target_type=FinancialAuditLog.TargetType.FINANCIAL_ADJUSTMENT,
            target_id=uuid.uuid4(),
            after_data={"amount_delta": "500.00"},
            reason="Test audit entry",
        )

    def test_audit_record_cannot_be_modified(self):
        self.audit.reason = "Modified reason"

        with self.assertRaises(ValidationError):
            self.audit.save()

    def test_audit_record_cannot_be_deleted(self):
        with self.assertRaises(ValidationError):
            self.audit.delete()

        self.assertTrue(
            FinancialAuditLog.objects.filter(
                id=self.audit.id
            ).exists()
        )
        

class FinancialAPITests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            phone_number="+919876543210",
            password="test-password",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Financial API Test Transport",
            phone_number="+919876543210",
        )

        start_time = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="API Test Customer",
            customer_phone="",
            pickup_location="Chennai",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start_time,
            planned_end_datetime=start_time + timedelta(hours=5),
            status=Trip.Status.DRAFT,
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)

        self.payment_url = reverse(
            "customer-payment-create",
            kwargs={"trip_id": self.trip.id},
        )

    def payment_data(self, amount="5000.00"):
        return {
            "amount": amount,
            "payment_method": "UPI",
            "payer_name": "API Test Customer",
            "recipient_type": "BUSINESS",
            "received_on_behalf_of_business": False,
        }

    def create_existing_payment(self):
        return create_customer_payment(
            owner=self.owner,
            trip_id=self.trip.id,
            payment_data={
                "amount": Decimal("5000.00"),
                "payment_method": Payment.PaymentMethod.UPI,
                "payer_name": "API Test Customer",
                "recipient_type": Payment.RecipientType.BUSINESS,
                "received_on_behalf_of_business": False,
            },
        )

    # CUSTOMER PAYMENT API TESTS

    def test_owner_can_create_customer_payment(self):
        response = self.client.post(
            self.payment_url,
            self.payment_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            Payment.objects.filter(trip=self.trip).count(),
            1,
        )

        payment = Payment.objects.get(trip=self.trip)

        self.assertEqual(payment.recorded_by, self.owner)
        self.assertEqual(payment.amount, Decimal("5000.00"))

    def test_unauthenticated_user_cannot_create_payment(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.payment_url,
            self.payment_data(),
            format="json",
        )

        self.assertIn(response.status_code, [401, 403])
        self.assertEqual(
            Payment.objects.filter(trip=self.trip).count(),
            0,
        )

    def test_invalid_payment_amount_is_rejected(self):
        response = self.client.post(
            self.payment_url,
            self.payment_data(amount="0.00"),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Payment.objects.filter(trip=self.trip).count(),
            0,
        )

    # CUSTOMER REFUND API TESTS

    def test_owner_can_create_customer_refund(self):
        payment = self.create_existing_payment()

        refund_url = reverse(
            "customer-refund-create",
            kwargs={"payment_id": payment.id},
        )

        response = self.client.post(
            refund_url,
            {
                "amount": "2000.00",
                "refund_method": "UPI",
                "reason": "Customer refund",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        refund = Refund.objects.get(payment=payment)

        self.assertEqual(refund.amount, Decimal("2000.00"))
        self.assertEqual(refund.recorded_by, self.owner)

    def test_refund_greater_than_remaining_amount_is_rejected(self):
        payment = self.create_existing_payment()

        create_customer_refund(
            owner=self.owner,
            payment_id=payment.id,
            refund_data={
                "amount": Decimal("3000.00"),
                "refund_method": Payment.PaymentMethod.UPI,
                "reason": "First partial refund",
            },
        )

        refund_url = reverse(
            "customer-refund-create",
            kwargs={"payment_id": payment.id},
        )

        response = self.client.post(
            refund_url,
            {
                "amount": "2500.00",
                "refund_method": "UPI",
                "reason": "Excessive refund attempt",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            Refund.objects.filter(payment=payment).count(),
            1,
        )

    def test_another_owner_cannot_refund_payment(self):
        payment = self.create_existing_payment()

        another_owner = User.objects.create_user(
            phone_number="+919876543219",
            password="test-password",
        )

        self.client.force_authenticate(user=another_owner)

        refund_url = reverse(
            "customer-refund-create",
            kwargs={"payment_id": payment.id},
        )

        response = self.client.post(
            refund_url,
            {
                "amount": "1000.00",
                "refund_method": "UPI",
                "reason": "Unauthorized refund attempt",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            Refund.objects.filter(payment=payment).count(),
            0,
        )
        # HELPERS FOR THE REMAINING FINANCIAL API TESTS

    def create_driver_payment_arrangement(self):
        driver_user = User.objects.create_user(
        phone_number="+919876543221",
        password="test-password",
    )

        driver = DriverProfile.objects.create(
        user=driver_user,
        full_name="API Test Driver",
    )

    # The active DriverPayment must use the driver assigned to this trip.
        self.trip.driver = driver
        self.trip.save(update_fields=["driver"])

        return DriverPayment.objects.create(
        trip=self.trip,
        business=self.business,
        driver=driver,
        version=1,
        agreed_amount=Decimal("12000.00"),
        status=DriverPayment.Status.ACTIVE,
        created_by=self.owner,
    )
    def create_existing_commission(self):
        return Commission.objects.create(
            trip=self.trip,
            business=self.business,
            commission_type=Commission.CommissionType.BROKER,
            calculation_method=Commission.CalculationMethod.FIXED,
            percentage_rate=None,
            fixed_amount=Decimal("1000.00"),
            calculation_base=Decimal("20000.00"),
            calculated_amount=Decimal("1000.00"),
            payer_type=Commission.PayerType.BUSINESS,
            recipient_type=Commission.RecipientType.BROKER,
            recipient_name="API Test Broker",
            status=Commission.Status.EARNED,
            earned_at=timezone.now(),
            created_by=self.owner,
        )

    # DRIVER PAYMENT API TESTS

    def test_owner_can_create_driver_payment_transaction(self):
        arrangement = self.create_driver_payment_arrangement()

        url = reverse(
            "driver-payment-transaction-create",
            kwargs={"driver_payment_id": arrangement.id},
        )

        response = self.client.post(
            url,
            {
                "amount": "3000.00",
                "payment_method": "CASH",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(
            DriverPaymentTransaction.objects.filter(
                driver_payment=arrangement
            ).count(),
            1,
        )

        transaction = DriverPaymentTransaction.objects.get(
            driver_payment=arrangement
        )

        self.assertEqual(transaction.amount, Decimal("3000.00"))
        self.assertEqual(transaction.recorded_by, self.owner)

    def test_owner_can_view_driver_payment_summary(self):
        arrangement = self.create_driver_payment_arrangement()

        url = reverse(
            "driver-payment-summary",
            kwargs={"driver_payment_id": arrangement.id},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)

    def test_another_owner_cannot_view_driver_payment_summary(self):
        arrangement = self.create_driver_payment_arrangement()

        another_owner = User.objects.create_user(
            phone_number="+919876543222",
            password="test-password",
        )
        self.client.force_authenticate(user=another_owner)

        url = reverse(
            "driver-payment-summary",
            kwargs={"driver_payment_id": arrangement.id},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)

    # SETTLEMENT API TESTS

    def test_owner_can_create_customer_payment_settlement(self):
        payment = self.create_existing_payment()

        url = reverse("settlement-create")

        response = self.client.post(
            url,
            {
                "transaction_type": "CUSTOMER_PAYMENT",
                "transaction_id": str(payment.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        self.assertTrue(
            Settlement.objects.filter(payment=payment).exists()
        )

    # RENT ADJUSTMENT API TESTS

    def test_owner_can_create_rent_adjustment(self):
        url = reverse(
            "rent-adjustment-create",
            kwargs={"trip_id": self.trip.id},
        )

        response = self.client.post(
            url,
            {
                "amount_delta": "-1000.00",
                "reason": "Customer-approved rent reduction",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        adjustment = FinancialAdjustment.objects.get(
            trip=self.trip,
            adjustment_type=(
                FinancialAdjustment.AdjustmentType.RENT_CORRECTION
            ),
        )

        self.assertEqual(
            adjustment.amount_delta,
            Decimal("-1000.00"),
        )

        # The original trip rent must not be overwritten.
        self.trip.refresh_from_db()
        self.assertEqual(
            self.trip.agreed_rent,
            Decimal("20000.00"),
        )

    # COMMISSION ADJUSTMENT API TESTS

    def test_owner_can_create_commission_adjustment(self):
        commission = self.create_existing_commission()

        url = reverse(
            "commission-adjustment-create",
            kwargs={"commission_id": commission.id},
        )

        response = self.client.post(
            url,
            {
                "amount_delta": "200.00",
                "reason": "Additional broker charge",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        adjustment = FinancialAdjustment.objects.get(
            commission=commission,
            adjustment_type=(
                FinancialAdjustment.AdjustmentType.COMMISSION_CORRECTION
            ),
        )

        self.assertEqual(
            adjustment.amount_delta,
            Decimal("200.00"),
        )

    # TRIP FINANCIAL SUMMARY API TESTS

    def test_owner_can_view_trip_financial_summary(self):
        url = reverse(
            "trip-financial-summary",
            kwargs={"trip_id": self.trip.id},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)

    def test_another_owner_cannot_view_trip_financial_summary(self):
        another_owner = User.objects.create_user(
            phone_number="+919876543223",
            password="test-password",
        )
        self.client.force_authenticate(user=another_owner)

        url = reverse(
            "trip-financial-summary",
            kwargs={"trip_id": self.trip.id},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)

    def test_another_owner_cannot_create_customer_payment(self):
        another_owner = User.objects.create_user(
            phone_number="+919876543230",
            password="test-password",
        )
        self.client.force_authenticate(user=another_owner)

        response = self.client.post(
            self.payment_url,
            self.payment_data(amount="1000.00"),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Payment.objects.filter(trip=self.trip).count(),
            0,
        )

    def test_another_owner_cannot_create_driver_payment_transaction(self):
        arrangement = self.create_driver_payment_arrangement()

        another_owner = User.objects.create_user(
            phone_number="+919876543231",
            password="test-password",
        )
        self.client.force_authenticate(user=another_owner)

        url = reverse(
            "driver-payment-transaction-create",
            kwargs={"driver_payment_id": arrangement.id},
        )

        response = self.client.post(
            url,
            {
                "amount": "1000.00",
                "payment_method": "CASH",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            DriverPaymentTransaction.objects.filter(
                driver_payment=arrangement
            ).count(),
            0,
        )

    def test_another_owner_cannot_create_settlement(self):
        payment = self.create_existing_payment()

        another_owner = User.objects.create_user(
            phone_number="+919876543232",
            password="test-password",
        )
        self.client.force_authenticate(user=another_owner)

        response = self.client.post(
            reverse("settlement-create"),
            {
                "transaction_type": "CUSTOMER_PAYMENT",
                "transaction_id": str(payment.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            Settlement.objects.filter(payment=payment).exists()
        )

    def test_another_owner_cannot_create_rent_adjustment(self):
        another_owner = User.objects.create_user(
            phone_number="+919876543233",
            password="test-password",
        )
        self.client.force_authenticate(user=another_owner)

        url = reverse(
            "rent-adjustment-create",
            kwargs={"trip_id": self.trip.id},
        )

        response = self.client.post(
            url,
            {
                "amount_delta": "-500.00",
                "reason": "Unauthorized adjustment attempt",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            FinancialAdjustment.objects.filter(
                trip=self.trip
            ).exists()
        )

    def test_another_owner_cannot_create_commission_adjustment(self):
        commission = self.create_existing_commission()

        another_owner = User.objects.create_user(
            phone_number="+919876543234",
            password="test-password",
        )
        self.client.force_authenticate(user=another_owner)

        url = reverse(
            "commission-adjustment-create",
            kwargs={"commission_id": commission.id},
        )

        response = self.client.post(
            url,
            {
                "amount_delta": "100.00",
                "reason": "Unauthorized commission adjustment",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            FinancialAdjustment.objects.filter(
                commission=commission
            ).exists()
        )
    
    def test_unauthenticated_user_cannot_create_refund(self):
        payment = self.create_existing_payment()
        self.client.force_authenticate(user=None)

        url = reverse(
            "customer-refund-create",
            kwargs={"payment_id": payment.id},
        )

        response = self.client.post(
            url,
            {
                "amount": "1000.00",
                "refund_method": "UPI",
                "reason": "Test refund",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(Refund.objects.filter(payment=payment).count(), 0)

    def test_unauthenticated_user_cannot_create_driver_payment(self):
        arrangement = self.create_driver_payment_arrangement()
        self.client.force_authenticate(user=None)

        url = reverse(
            "driver-payment-transaction-create",
            kwargs={"driver_payment_id": arrangement.id},
        )

        response = self.client.post(
            url,
            {
                "amount": "1000.00",
                "payment_method": "CASH",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            DriverPaymentTransaction.objects.filter(
                driver_payment=arrangement
            ).count(),
            0,
        )

    def test_unauthenticated_user_cannot_create_settlement(self):
        payment = self.create_existing_payment()
        self.client.force_authenticate(user=None)

        response = self.client.post(
            reverse("settlement-create"),
            {
                "transaction_type": "CUSTOMER_PAYMENT",
                "transaction_id": str(payment.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertFalse(
            Settlement.objects.filter(payment=payment).exists()
        )

    def test_unauthenticated_user_cannot_create_rent_adjustment(self):
        self.client.force_authenticate(user=None)

        url = reverse(
            "rent-adjustment-create",
            kwargs={"trip_id": self.trip.id},
        )

        response = self.client.post(
            url,
            {
                "amount_delta": "-500.00",
                "reason": "Test adjustment",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertFalse(
            FinancialAdjustment.objects.filter(trip=self.trip).exists()
        )

    def test_unauthenticated_user_cannot_view_trip_financial_summary(self):
        self.client.force_authenticate(user=None)

        url = reverse(
            "trip-financial-summary",
            kwargs={"trip_id": self.trip.id},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 401)

