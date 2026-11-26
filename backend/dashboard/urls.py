from django.urls import path

from .views import (
    DashboardSummaryAPIView,
    MonthlyFinancialReportAPIView,
    RecentTripsAPIView,
    TripIncomeReportAPIView,
    MonthlyPDFReportAPIView,
    DriverDashboardAPIView,
)

urlpatterns = [
    path(
        "summary/",
        DashboardSummaryAPIView.as_view(),
        name="dashboard-summary",
    ),
    
    path(
        "monthly-report/",
        MonthlyFinancialReportAPIView.as_view(),
        name="dashboard-monthly-report",
    ),
    
    path(
        "recent-trips/",
        RecentTripsAPIView.as_view(),
        name="dashboard-recent-trips",
    ),
    path(
        "trip-income/",
        TripIncomeReportAPIView.as_view(),
        name="dashboard-trip-income",
    ),
    path(
        "monthly-report/pdf/",
        MonthlyPDFReportAPIView.as_view(),
        name="dashboard-monthly-report-pdf",
    ),
    path(
        "driver/",
        DriverDashboardAPIView.as_view(),
        name="driver-dashboard",
    ),
]