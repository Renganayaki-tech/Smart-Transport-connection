import calendar
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .serializers import (
    DashboardFilterSerializer,
    RecentTripSerializer,
    TripIncomeSerializer,
    DriverDashboardSerializer,
)

from .services import (
    get_dashboard_summary,
    get_six_month_financial_report,
    get_recent_trips,
    get_trip_income_report,
    get_owner_businesses,
    get_driver_dashboard_data,
)

class DashboardSummaryAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        serializer = DashboardFilterSerializer(
            data=request.query_params
        )

        serializer.is_valid(raise_exception=True)

        year = serializer.validated_data["year"]
        month = serializer.validated_data["month"]

        summary = get_dashboard_summary(
            owner=request.user,
            year=year,
            month=month,
        )

        return Response(summary)


class MonthlyFinancialReportAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        serializer = DashboardFilterSerializer(
            data=request.query_params
        )

        serializer.is_valid(raise_exception=True)

        year = serializer.validated_data["year"]
        month = serializer.validated_data["month"]

        report = get_six_month_financial_report(
            owner=request.user,
            year=year,
            month=month,
        )

        return Response({
            "year": year,
            "month": month,
            "results": report,
        })


class RecentTripsAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        trips = get_recent_trips(
            owner=request.user
        )

        serializer = RecentTripSerializer(
            trips,
            many=True,
        )

        return Response({
            "count": len(serializer.data),
            "results": serializer.data,
        })


class TripIncomeReportAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        filter_serializer = DashboardFilterSerializer(
            data=request.query_params
        )

        filter_serializer.is_valid(raise_exception=True)

        year = filter_serializer.validated_data["year"]
        month = filter_serializer.validated_data["month"]

        report = get_trip_income_report(
            owner=request.user,
            year=year,
            month=month,
        )

        serializer = TripIncomeSerializer(
            report,
            many=True,
        )

        return Response({
            "year": year,
            "month": month,
            "count": len(serializer.data),
            "results": serializer.data,
        })


class MonthlyPDFReportAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        # Step 1: Validate month and year
        filter_serializer = DashboardFilterSerializer(
            data=request.query_params
        )

        filter_serializer.is_valid(raise_exception=True)

        year = filter_serializer.validated_data["year"]
        month = filter_serializer.validated_data["month"]

        # Step 2: Get dashboard and trip report data
        summary = get_dashboard_summary(
            owner=request.user,
            year=year,
            month=month,
        )

        trip_report = get_trip_income_report(
            owner=request.user,
            year=year,
            month=month,
        )

        # Step 3: Get business name(s)
        businesses = get_owner_businesses(
            owner=request.user
        )

        business_names = [
            business.business_name for business in businesses
        ]

        if len(business_names) == 1:
            business_label = business_names[0]
        elif business_names:
            business_label = "All owned businesses"
        else:
            business_label = "No business registered"

        # Step 4: Create PDF in memory
        buffer = BytesIO()

        document = SimpleDocTemplate(
            buffer,
            pagesize=landscape(A4),
            rightMargin=15 * mm,
            leftMargin=15 * mm,
            topMargin=15 * mm,
            bottomMargin=15 * mm,
        )

        styles = getSampleStyleSheet()

        elements = []

        # Step 5: Add PDF heading
        elements.append(
            Paragraph(
                "ManiLoad - Monthly Financial Report",
                styles["Title"],
            )
        )

        elements.append(Spacer(1, 5 * mm))

        elements.append(
            Paragraph(
                f"Business: {business_label}",
                styles["Heading2"],
            )
        )

        elements.append(
            Paragraph(
                f"Report Period: {calendar.month_name[month]} {year}",
                styles["Normal"],
            )
        )

        elements.append(
            Paragraph(
                f"Generated On: {timezone.localtime().strftime('%d-%m-%Y %I:%M %p')}",
                styles["Normal"],
            )
        )

        elements.append(Spacer(1, 8 * mm))

        # Step 6: Format financial amounts
        def format_rupees(value):

            if value is None:
                return "Not yet available"

            return f"Rs. {value:,.2f}"

        # Step 7: Create KPI table
        kpi_data = [
            ["Metric", "Amount"],
            ["Total Trips", str(summary["total_trips"])],
            ["Revenue", format_rupees(summary["revenue"])],
            ["Collections", format_rupees(summary["collections"])],
            ["Approved Expenses", format_rupees(summary["expenses"])],
            ["Customer Outstanding", format_rupees(summary["outstanding"])],
            ["Net Profit", format_rupees(summary["net_profit"])],
        ]

        kpi_table = Table(
            kpi_data,
            colWidths=[90 * mm, 90 * mm],
        )

        kpi_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("PADDING", (0, 0), (-1, -1), 7),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
            ])
        )

        elements.append(
            Paragraph(
                "Monthly Dashboard Summary",
                styles["Heading2"],
            )
        )

        elements.append(Spacer(1, 3 * mm))
        elements.append(kpi_table)
        elements.append(Spacer(1, 8 * mm))

        # Step 8: Create trip-wise income report
        elements.append(
            Paragraph(
                "Trip-wise Income Report",
                styles["Heading2"],
            )
        )

        elements.append(Spacer(1, 3 * mm))

        trip_table_data = [[
            "Date",
            "Customer",
            "Status",
            "Adjusted Rent",
            "Collections",
            "Outstanding",
            "Driver Cost",
            "Commission",
            "Expenses",
            "Revenue",
            "Profit",
        ]]

        for trip in trip_report:

            trip_date = trip["trip_date"]

            if trip_date:
                trip_date = timezone.localtime(
                    trip_date
                ).strftime("%d-%m-%Y")
            else:
                trip_date = "-"

            trip_table_data.append([
                trip_date,
                str(trip["customer_name"] or "-"),
                str(trip["status"]),
                format_rupees(trip["adjusted_rent"]),
                format_rupees(trip["collections"]),
                format_rupees(trip["outstanding"]),
                format_rupees(trip["driver_compensation"]),
                format_rupees(trip["commission_cost"]),
                format_rupees(trip["approved_expenses"]),
                format_rupees(trip["recognized_revenue"]),
                format_rupees(trip["net_profit"]),
            ])

        if len(trip_table_data) == 1:

            elements.append(
                Paragraph(
                    "No trips found for this month.",
                    styles["Normal"],
                )
            )

        else:

            trip_table = Table(
                trip_table_data,
                colWidths=[
                    22 * mm,
                    30 * mm,
                    20 * mm,
                    25 * mm,
                    25 * mm,
                    25 * mm,
                    23 * mm,
                    23 * mm,
                    23 * mm,
                    25 * mm,
                    25 * mm,
                ],
                repeatRows=1,
            )

            trip_table.setStyle(
                TableStyle([
                    (
                        "BACKGROUND",
                        (0, 0),
                        (-1, 0),
                        colors.HexColor("#1F4E78"),
                    ),
                    (
                        "TEXTCOLOR",
                        (0, 0),
                        (-1, 0),
                        colors.white,
                    ),
                    (
                        "GRID",
                        (0, 0),
                        (-1, -1),
                        0.5,
                        colors.grey,
                    ),
                    (
                        "PADDING",
                        (0, 0),
                        (-1, -1),
                        4,
                    ),
                    (
                        "FONTSIZE",
                        (0, 0),
                        (-1, -1),
                        6,
                    ),
                    (
                        "VALIGN",
                        (0, 0),
                        (-1, -1),
                        "MIDDLE",
                    ),
                    (
                        "ALIGN",
                        (3, 1),
                        (-1, -1),
                        "RIGHT",
                    ),
                ])
            )

            elements.append(trip_table)

        # Step 9: Generate PDF
        document.build(elements)

        # Step 10: Return downloadable PDF
        buffer.seek(0)

        response = HttpResponse(
            buffer.getvalue(),
            content_type="application/pdf",
        )

        response["Content-Disposition"] = (
            f'attachment; filename="ManiLoad_Report_{year}_{month:02d}.pdf"'
        )

        return response

class DriverDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            driver_profile = request.user.driver_profile
        except AttributeError:
            return Response(
                {"detail": "Driver profile not found."},
                status=403,
            )
        if not driver_profile.is_active:
            return Response(
                {"detail": "Your driver account is inactive."},
                status=403,
            )

        dashboard_data = get_driver_dashboard_data(
            driver_profile
        )

        serializer = DriverDashboardSerializer(
            instance=dashboard_data
        )

        return Response(serializer.data)