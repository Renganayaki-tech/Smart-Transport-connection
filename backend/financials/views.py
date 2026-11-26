from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from trips.models import Trip

from .models import DriverPayment
from .serializers import (
    CustomerPaymentCreateSerializer,
    CustomerPaymentReadSerializer,
    CustomerRefundCreateSerializer,
    CustomerRefundReadSerializer,
    DriverPaymentTransactionCreateSerializer,
    DriverPaymentTransactionReadSerializer,
    SettlementCreateSerializer,
    SettlementReadSerializer,
    FinancialAdjustmentCreateSerializer,
    FinancialAdjustmentReadSerializer,
)
from .services import (
    create_customer_payment,
    create_customer_refund,
    get_driver_payment_summary,
    create_driver_payment_transaction,
    create_settlement,
    get_trip_financial_summary,
    create_rent_adjustment,
    create_commission_adjustment,
)

def convert_django_validation_error(exc):
    """
    Convert Django's ValidationError into DRF's ValidationError,
    so the API returns a proper HTTP 400 response.
    """
    if hasattr(exc, "message_dict"):
        return ValidationError(exc.message_dict)

    return ValidationError({"detail": exc.messages})


class CustomerPaymentCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, trip_id):
        serializer = CustomerPaymentCreateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        try:
            payment = create_customer_payment(
                owner=request.user,
                trip_id=trip_id,
                payment_data=serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise convert_django_validation_error(exc)

        response_serializer = CustomerPaymentReadSerializer(payment)

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class CustomerRefundCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, payment_id):
        serializer = CustomerRefundCreateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        try:
            refund = create_customer_refund(
                owner=request.user,
                payment_id=payment_id,
                refund_data=serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise convert_django_validation_error(exc)

        response_serializer = CustomerRefundReadSerializer(refund)

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class DriverPaymentTransactionCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, driver_payment_id):
        serializer = DriverPaymentTransactionCreateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        try:
            payment_transaction = create_driver_payment_transaction(
                owner=request.user,
                driver_payment_id=driver_payment_id,
                payment_data=serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise convert_django_validation_error(exc)

        response_serializer = DriverPaymentTransactionReadSerializer(
            payment_transaction
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class DriverPaymentSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, driver_payment_id):
        driver_payment = get_object_or_404(
            DriverPayment,
            id=driver_payment_id,
            business__owner=request.user,
        )

        try:
            summary = get_driver_payment_summary(
                driver_payment=driver_payment
            )
        except DjangoValidationError as exc:
            raise convert_django_validation_error(exc)

        return Response(summary, status=status.HTTP_200_OK)


class SettlementCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SettlementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            settlement = create_settlement(
                owner=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise convert_django_validation_error(exc)

        response_serializer = SettlementReadSerializer(settlement)

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class RentAdjustmentCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, trip_id):
        serializer = FinancialAdjustmentCreateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        try:
            adjustment = create_rent_adjustment(
                owner=request.user,
                trip_id=trip_id,
                **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise convert_django_validation_error(exc)

        response_serializer = FinancialAdjustmentReadSerializer(
            adjustment
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class CommissionAdjustmentCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, commission_id):
        serializer = FinancialAdjustmentCreateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        try:
            adjustment = create_commission_adjustment(
                owner=request.user,
                commission_id=commission_id,
                **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise convert_django_validation_error(exc)

        response_serializer = FinancialAdjustmentReadSerializer(
            adjustment
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class TripFinancialSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, trip_id):
        trip = get_object_or_404(
            Trip,
            id=trip_id,
            business__owner=request.user,
        )

        try:
            summary = get_trip_financial_summary(trip=trip)
        except DjangoValidationError as exc:
            raise convert_django_validation_error(exc)

        return Response(summary, status=status.HTTP_200_OK)