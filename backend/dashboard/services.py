from datetime import date, datetime, time
import calendar
from django.utils import timezone

from businesses.models import Business
from trips.models import Trip
from expenses.models import Expense
from financials.models import(
    Payment,
    Refund,
    DriverPayment
)
from financials.services import (
    get_trip_financial_summary,
    get_customer_outstanding,
    get_driver_payment_summary,
)

from decimal import Decimal
from django.db.models import Q,Sum

def get_owner_businesses(owner):
    """
    Return all businesses belonging to the logged-in owner.
    """
    return Business.objects.filter(
        owner=owner
    )
    
def get_month_date_range(year, month):
    """
    Return the first and last date of a selected month.
    """
    first_day = date(year, month, 1)

    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)

    last_day = next_month - date.resolution

    return first_day, last_day

def get_month_datetime_range(year, month):
    """
    Return timezone-aware start and end boundaries
    for a month in the configured local timezone.
    """
    first_day, last_day = get_month_date_range(year, month)

    timezone_obj = timezone.get_current_timezone()

    start_datetime = timezone.make_aware(
        datetime.combine(first_day, time.min),
        timezone_obj,
    )

    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)

    end_datetime = timezone.make_aware(
        datetime.combine(next_month, time.min),
        timezone_obj,
    )

    return start_datetime, end_datetime

def get_total_trips(owner, year, month):
    """
    Count trips belonging to the owner's businesses
    for the selected month.
    """
    start_datetime, end_datetime = get_month_datetime_range(
        year,
        month,
    )

    businesses = get_owner_businesses(owner)

    return Trip.objects.filter(
        business__in=businesses,
        planned_start_datetime__gte=start_datetime,
        planned_start_datetime__lt=end_datetime,
    ).count()
    
def get_monthly_revenue(owner, year, month):
    """
    Calculate recognized revenue from trips completed
    during the selected month.
    """
    start_datetime, end_datetime = get_month_datetime_range(
        year,
        month,
    )

    businesses = get_owner_businesses(owner)

    completed_trips = Trip.objects.filter(
        business__in=businesses,
        status=Trip.Status.COMPLETED,
        completed_at__gte=start_datetime,
        completed_at__lt=end_datetime,
    ).select_related("business")

    total_revenue = Decimal("0.00")

    for trip in completed_trips:
        summary = get_trip_financial_summary(trip=trip)

        total_revenue += summary["profitability"]["recognized_revenue"]

    return total_revenue

def get_monthly_collections(owner, year, month):
    """
    Calculate eligible customer payments received during
    the selected month, minus refunds issued during that month.
    """
    first_day, last_day = get_month_date_range(year, month)

    businesses = get_owner_businesses(owner)

    eligible_payments = Payment.objects.filter(
        business__in=businesses,
        payment_purpose=Payment.PaymentPurpose.CUSTOMER_RENT,
    ).filter(
        Q(recipient_type=Payment.RecipientType.BUSINESS)
        |
        Q(
            recipient_type=Payment.RecipientType.DRIVER,
            received_on_behalf_of_business=True,
        )
    )

    payment_total = eligible_payments.filter(
        payment_date__range=(first_day, last_day)
    ).aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")

    refund_total = Refund.objects.filter(
        payment__in=eligible_payments,
        refund_date__range=(first_day, last_day),
    ).aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")

    return payment_total - refund_total

def get_monthly_expenses(owner, year, month):
    """
    Calculate approved expenses recorded during the selected month.
    """
    first_day, last_day = get_month_date_range(year, month)

    businesses = get_owner_businesses(owner)

    total_expenses = Expense.objects.filter(
        business__in=businesses,
        status=Expense.Status.APPROVED,
        expense_date__range=(first_day, last_day),
    ).aggregate(
        total=Sum("amount")
    )["total"]

    return total_expenses or Decimal("0.00")

def get_current_outstanding(owner):
    """
    Calculate current outstanding customer rent
    across the owner's non-cancelled trips.
    """
    businesses = get_owner_businesses(owner)

    trips = Trip.objects.filter(
        business__in=businesses,
    ).exclude(
        status=Trip.Status.CANCELLED
    ).select_related("business")

    total_outstanding = Decimal("0.00")

    for trip in trips:
        outstanding = get_customer_outstanding(trip=trip)
        total_outstanding += outstanding

    return total_outstanding

def get_monthly_net_profit(owner, year, month):
    """
    Calculate net profit from trips completed
    during the selected month.
    """
    start_datetime, end_datetime = get_month_datetime_range(
        year,
        month,
    )

    businesses = get_owner_businesses(owner)

    completed_trips = Trip.objects.filter(
        business__in=businesses,
        status=Trip.Status.COMPLETED,
        completed_at__gte=start_datetime,
        completed_at__lt=end_datetime,
    ).select_related("business")

    total_profit = Decimal("0.00")

    for trip in completed_trips:
        summary = get_trip_financial_summary(trip=trip)

        total_profit += summary["profitability"]["net_profit"]

    return total_profit

def get_dashboard_summary(owner, year, month):
    """
    Return all six dashboard KPI values
    for the selected month.
    """

    return {
        "year": year,
        "month": month,

        "total_trips": get_total_trips(
            owner, year, month
        ),

        "revenue": get_monthly_revenue(
            owner, year, month
        ),

        "collections": get_monthly_collections(
            owner, year, month
        ),

        "expenses": get_monthly_expenses(
            owner, year, month
        ),

        "outstanding": get_current_outstanding(
            owner
        ),

        "net_profit": get_monthly_net_profit(
            owner, year, month
        ),
    }
    
def get_six_month_financial_report(owner, year, month):
    """
    Return revenue, expenses and profit
    for the selected month and previous five months.
    """
    report = []

    for offset in range(5, -1, -1):
        month_index = (year * 12 + month - 1) - offset

        report_year, zero_based_month = divmod(
            month_index,
            12,
        )

        report_month = zero_based_month + 1

        revenue = get_monthly_revenue(
            owner, report_year, report_month
        )

        expenses = get_monthly_expenses(
            owner, report_year, report_month
        )

        profit = get_monthly_net_profit(
            owner, report_year, report_month
        )

        report.append({
            "year": report_year,
            "month": report_month,
            "month_label": f"{calendar.month_abbr[report_month]} {report_year}",
            "revenue": revenue,
            "expenses": expenses,
            "profit": profit,
            
        })

    return report

def get_recent_trips(owner):
    """
    Return the latest five trips belonging
    to the owner's businesses.
    """
    businesses = get_owner_businesses(owner)

    trips = Trip.objects.filter(
        business__in=businesses,
    ).select_related(
        "business",
        "vehicle",
        "driver",
    ).order_by(
        "-created_at"
    )[:5]

    return trips

def get_trip_income_report(owner, year, month):
    """
    Return trip-wise financial information for trips
    planned during the selected month.
    """
    start_datetime, end_datetime = get_month_datetime_range(
        year,
        month,
    )

    businesses = get_owner_businesses(owner)

    trips = Trip.objects.filter(
        business__in=businesses,
        planned_start_datetime__gte=start_datetime,
        planned_start_datetime__lt=end_datetime,
    ).select_related(
        "business",
        "vehicle",
        "driver",
    ).order_by(
        "planned_start_datetime"
    )

    report = []

    for trip in trips:
        summary = get_trip_financial_summary(trip=trip)

        report.append({
            "trip_id": trip.id,
            "customer_name": trip.customer_name,
            "trip_date": trip.planned_start_datetime,
            "status": trip.status,

            "agreed_rent": summary["customer"]["agreed_rent"],
            "adjusted_rent": summary["customer"]["adjusted_rent"],
            "collections": summary["customer"]["net_collections"],
            "outstanding": summary["customer"]["outstanding"],

            "driver_compensation": summary["driver"]["agreed_compensation"],

            "commission_cost": summary["commissions"]["total_business_commission_cost"],

            "approved_expenses": summary["expenses"]["approved_total"],

            "recognized_revenue": summary["profitability"]["recognized_revenue"],

            "net_profit": summary["profitability"]["net_profit"],
        })

    return report


def get_driver_trip_summary(driver_profile):
    """
    Return trip counts for the specified driver.
    """

    driver_trips = Trip.objects.filter(
        driver=driver_profile
    )

    return {
        "assigned": driver_trips.filter(
            status=Trip.Status.ASSIGNED
        ).count(),

        "in_progress": driver_trips.filter(
            status=Trip.Status.IN_PROGRESS
        ).count(),

        "completed": driver_trips.filter(
            status=Trip.Status.COMPLETED
        ).count(),
    }

def get_driver_dashboard_data(driver_profile):
    """
    Build dashboard data for one authenticated driver.

    All queries are scoped to this driver's profile or user.
    """

    zero = Decimal("0.00")

    # 1. Trips assigned to this driver only.
    driver_trips = Trip.objects.filter(
        driver=driver_profile
    )

    trip_summary = get_driver_trip_summary(driver_profile)

    recent_trips = driver_trips.order_by(
        "-updated_at"
    )[:5]

    # 2. Current driver payment arrangements only.
    # Superseded arrangements are deliberately excluded from
    # current agreed/received/remaining figures.
    active_arrangements = DriverPayment.objects.filter(
        driver=driver_profile,
        status=DriverPayment.Status.ACTIVE,
    )

    agreed_amount = zero
    received_amount = zero
    remaining_amount = zero

    for arrangement in active_arrangements:
        summary = get_driver_payment_summary(
            driver_payment=arrangement
        )

        agreed_amount += summary["agreed_amount"]
        received_amount += summary["total_paid"]
        remaining_amount += summary["remaining_payable"]

    # 3. Expenses submitted by this driver.
    driver_expenses = Expense.objects.filter(
        submitted_by=driver_profile.user
    )

    expense_totals = driver_expenses.aggregate(
        total=Sum("amount"),
        pending=Sum(
            "amount",
            filter=Q(status=Expense.Status.PENDING),
        ),
        approved=Sum(
            "amount",
            filter=Q(status=Expense.Status.APPROVED),
        ),
        rejected=Sum(
            "amount",
            filter=Q(status=Expense.Status.REJECTED),
        ),
    )

    expense_summary = {
        "pending": expense_totals["pending"] or zero,
        "approved": expense_totals["approved"] or zero,
        "rejected": expense_totals["rejected"] or zero,
        "total_submitted": expense_totals["total"] or zero,
        "pending_count": driver_expenses.filter(
            status=Expense.Status.PENDING
        ).count(),
        "approved_count": driver_expenses.filter(
            status=Expense.Status.APPROVED
        ).count(),
        "rejected_count": driver_expenses.filter(
            status=Expense.Status.REJECTED
        ).count(),
    }

    return {
        "trips": trip_summary,
        "payments": {
            "current_agreed": agreed_amount,
            "received_under_current_agreements": received_amount,
            "remaining_under_current_agreements": remaining_amount,
        },
        "expenses": expense_summary,
        "recent_trips": recent_trips,
    }