from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from businesses.models import Business
from drivers.models import DriverProfile
from trips.models import Trip

from dashboard.services import get_driver_trip_summary


class DashboardAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        User = get_user_model()

        # Create first owner
        self.owner = User.objects.create_user(
            phone_number="+919000000111",
            password="testpass123",
        )

        # Create second owner
        self.other_owner = User.objects.create_user(
            phone_number="+919000000222",
            password="testpass123",
        )

        # Create businesses
        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Test Transport",
            phone_number="+919000000111",
        )

        self.other_business = Business.objects.create(
            owner=self.other_owner,
            business_name="Other Transport",
            phone_number="+919000000222",
        )

        # Create a trip for November 2026
        start = timezone.make_aware(
            datetime(2026, 11, 18, 8, 0)
        )

        Trip.objects.create(
            business=self.business,
            created_by=self.owner,
            customer_name="Test Customer",
            customer_phone="",
            pickup_location="Madurai",
            drop_location="Chennai",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=8),
            status=Trip.Status.DRAFT,
        )
        Trip.objects.create(
            business=self.other_business,
            created_by=self.other_owner,
            customer_name="Other Owner Customer",
            customer_phone="",
            pickup_location="Coimbatore",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("5.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("10000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=6),
            status=Trip.Status.DRAFT,
        )

        # Authenticate as first owner
        self.client.force_authenticate(
            user=self.owner
        )

    def test_dashboard_summary(self):
        response = self.client.get(
            "/api/dashboard/summary/?year=2026&month=11"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_trips"], 1)
        self.assertEqual(response.data["revenue"], Decimal("0.00"))

    def test_monthly_financial_report(self):
        response = self.client.get(
            "/api/dashboard/monthly-report/?year=2026&month=11"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 6)

    def test_recent_trips(self):
        response = self.client.get(
            "/api/dashboard/recent-trips/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_trip_income_report(self):
        response = self.client.get(
            "/api/dashboard/trip-income/?year=2026&month=11"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

        trip = response.data["results"][0]

        self.assertEqual(
            trip["customer_name"],
            "Test Customer",
        )

        self.assertIsNone(trip["recognized_revenue"])
        self.assertIsNone(trip["net_profit"])

    def test_monthly_pdf_report(self):
        response = self.client.get(
            "/api/dashboard/monthly-report/pdf/?year=2026&month=11"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response["Content-Type"],
            "application/pdf",
        )

        self.assertTrue(
            response.content.startswith(b"%PDF")
        )

    def test_invalid_month(self):
        response = self.client.get(
            "/api/dashboard/summary/?year=2026&month=13"
        )

        self.assertEqual(response.status_code, 400)

    def test_unauthenticated_access(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(
            "/api/dashboard/summary/?year=2026&month=11"
        )

        self.assertEqual(response.status_code, 401)

    def test_owner_data_isolation(self):
        response = self.client.get(
            "/api/dashboard/recent-trips/"
        )

        self.assertEqual(response.status_code, 200)

        customer_names = [
            trip["customer_name"]
            for trip in response.data["results"]
        ]

        self.assertIn("Test Customer", customer_names)
        self.assertNotIn("Other Owner Customer", customer_names)



class DriverTripSummaryTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.owner = User.objects.create_user(
            phone_number="+919000000555",
            password="testpass123",
        )

        self.other_owner = User.objects.create_user(
            phone_number="+919000000666",
            password="testpass123",
        )

        self.driver_user = User.objects.create_user(
            phone_number="+919000000333",
            password="testpass123",
        )

        self.other_driver_user = User.objects.create_user(
            phone_number="+919000000444",
            password="testpass123",
        )

        self.driver = DriverProfile.objects.create(
            user=self.driver_user,
            full_name="Test Driver",
        )

        self.other_driver = DriverProfile.objects.create(
            user=self.other_driver_user,
            full_name="Other Test Driver",
        )

        self.business = Business.objects.create(
            owner=self.owner,
            business_name="Driver Test Transport",
            phone_number="+919000000555",
        )

        self.other_business = Business.objects.create(
            owner=self.other_owner,
            business_name="Other Driver Transport",
            phone_number="+919000000666",
        )

        start = timezone.now() + timedelta(days=1)

        self.trip = Trip.objects.create(
            business=self.business,
            driver=self.driver,
            created_by=self.owner,
            customer_name="Driver Customer",
            customer_phone="",
            pickup_location="Madurai",
            drop_location="Chennai",
            goods_description="General Goods",
            load_quantity=Decimal("10.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("20000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=8),
            status=Trip.Status.DRAFT,
        )

        self.other_trip = Trip.objects.create(
            business=self.other_business,
            driver=self.other_driver,
            created_by=self.other_owner,
            customer_name="Other Driver Customer",
            customer_phone="",
            pickup_location="Coimbatore",
            drop_location="Bengaluru",
            goods_description="General Goods",
            load_quantity=Decimal("5.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("10000.00"),
            planned_start_datetime=start,
            planned_end_datetime=start + timedelta(hours=6),
            status=Trip.Status.DRAFT,
        )

    def test_empty_driver_trip_summary(self):
        summary = get_driver_trip_summary(self.driver)

        self.assertEqual(summary["assigned"], 0)
        self.assertEqual(summary["in_progress"], 0)
        self.assertEqual(summary["completed"], 0)

    def test_driver_trip_summary_counts_only_own_trips(self):
        Trip.objects.filter(pk=self.trip.pk).update(
            status=Trip.Status.ASSIGNED
        )

        Trip.objects.filter(pk=self.other_trip.pk).update(
            status=Trip.Status.COMPLETED
        )

        summary = get_driver_trip_summary(self.driver)

        self.assertEqual(summary["assigned"], 1)
        self.assertEqual(summary["in_progress"], 0)
        self.assertEqual(summary["completed"], 0)

    def test_driver_trip_summary_counts_all_statuses(self):
        Trip.objects.filter(pk=self.trip.pk).update(
            status=Trip.Status.ASSIGNED
        )

        Trip.objects.create(
            business=self.business,
            driver=self.driver,
            created_by=self.owner,
            customer_name="Second Customer",
            customer_phone="",
            pickup_location="Madurai",
            drop_location="Trichy",
            goods_description="General Goods",
            load_quantity=Decimal("5.00"),
            quantity_unit=Trip.QuantityUnit.TONNES,
            agreed_rent=Decimal("12000.00"),
            planned_start_datetime=timezone.now() + timedelta(days=2),
            planned_end_datetime=timezone.now() + timedelta(days=2, hours=5),
            status=Trip.Status.DRAFT,
        )

        Trip.objects.filter(
            driver=self.driver,
            customer_name="Second Customer",
        ).update(status=Trip.Status.IN_PROGRESS)

        summary = get_driver_trip_summary(self.driver)

        self.assertEqual(summary["assigned"], 1)
        self.assertEqual(summary["in_progress"], 1)
        self.assertEqual(summary["completed"], 0)
    
    def test_driver_dashboard_returns_own_data(self):
        # Make the driver's trip eligible for the assigned count.
        Trip.objects.filter(pk=self.trip.pk).update(
            status=Trip.Status.ASSIGNED
        )

        # Give the other driver's trip a different status.
        Trip.objects.filter(pk=self.other_trip.pk).update(
            status=Trip.Status.COMPLETED
        )

        client = APIClient()
        client.force_authenticate(user=self.driver_user)

        response = client.get("/api/dashboard/driver/")

        self.assertEqual(response.status_code, 200)

        self.assertIn("trips", response.data)
        self.assertIn("payments", response.data)
        self.assertIn("expenses", response.data)
        self.assertIn("recent_trips", response.data)

        # Only this driver's assigned trip should be counted.
        self.assertEqual(response.data["trips"]["assigned"], 1)
        self.assertEqual(response.data["trips"]["in_progress"], 0)
        self.assertEqual(response.data["trips"]["completed"], 0)

        # Recent trips must not expose another driver's trips.
        recent_customer_names = [
            trip["customer_name"]
            for trip in response.data["recent_trips"]
        ]

        self.assertIn("Driver Customer", recent_customer_names)
        self.assertNotIn("Other Driver Customer", recent_customer_names)

    def test_non_driver_cannot_access_driver_dashboard(self):
        client = APIClient()
        client.force_authenticate(user=self.owner)

        response = client.get("/api/dashboard/driver/")

        self.assertEqual(response.status_code, 403)
