from django.db import transaction
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from .models import Trip
from .serializers import (
    TripSerializer,
    TripAssignmentSerializer,
    TripStatusSerializer,
)
from .services import (
    assign_trip,
    transition_trip_status,
)


class TripListCreateView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        trips = Trip.objects.filter(
            business__owner=request.user
        ).select_related(
            "business",
            "vehicle",
            "driver",
            "created_by"
        )

        serializer = TripSerializer(
            trips,
            many=True,
            context={"request": request}
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK
        )

    def post(self, request):

        with transaction.atomic():

            serializer = TripSerializer(
                data=request.data,
                context={"request": request}
            )

            if serializer.is_valid():

                serializer.save(
                    created_by=request.user
                )

                return Response(
                    serializer.data,
                    status=status.HTTP_201_CREATED
                )

            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )


class TripDetailView(APIView):

    permission_classes = [IsAuthenticated]

    def get_object(self, request, trip_id):

        return get_object_or_404(
            Trip.objects.filter(
                business__owner=request.user
            ),
            id=trip_id
        )

    def get(self, request, trip_id):

        trip = self.get_object(request, trip_id)

        serializer = TripSerializer(
            trip,
            context={"request": request}
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK
        )

    def patch(self, request, trip_id):

        with transaction.atomic():

            trip = get_object_or_404(
                Trip.objects.select_for_update().filter(
                    business__owner=request.user
                ),
                id=trip_id
            )

            if trip.status != Trip.Status.DRAFT:

                return Response(
                    {
                        "detail": (
                            "Only Draft trips can be updated."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            serializer = TripSerializer(
                trip,
                data=request.data,
                partial=True,
                context={"request": request}
            )

            if serializer.is_valid():

                serializer.save()

                return Response(
                    serializer.data,
                    status=status.HTTP_200_OK
                )

            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )


class TripAssignmentView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, trip_id):

        serializer = TripAssignmentSerializer(
            data=request.data
        )

        if not serializer.is_valid():

            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            trip = assign_trip(
                owner=request.user,
                trip_id=trip_id,
                vehicle_id=serializer.validated_data["vehicle"],
                driver_id=serializer.validated_data["driver"],
                commissions=serializer.validated_data.get("commissions"),
                driver_payment_data=serializer.validated_data.get(
                    "driver_payment_data"
                ),
            )

        except ValidationError as error:

            return Response(
                {"detail": error.messages},
                status=status.HTTP_400_BAD_REQUEST
            )

        response_serializer = TripSerializer(
            trip,
            context={"request": request}
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK
        )


class TripStatusView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, trip_id):

        serializer = TripStatusSerializer(
            data=request.data
        )

        if not serializer.is_valid():

            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        try:

            trip = transition_trip_status(
                owner=request.user,
                trip_id=trip_id,
                new_status=serializer.validated_data["status"],
            )

        except ValidationError as error:

            return Response(
                {"detail": error.messages},
                status=status.HTTP_400_BAD_REQUEST
            )

        response_serializer = TripSerializer(
            trip,
            context={"request": request}
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK
        )
