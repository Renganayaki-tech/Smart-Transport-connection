from django.db import transaction
from django.db.models import Q
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from .models import Trip
from drivers.models import DriverBusiness, DriverProfile
from vehicles.models import Vehicle
from .eligibility import validate_vehicle_for_business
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



class TripAssignmentOptionsView(APIView):
    """Return only currently eligible driver/vehicle combinations for a trip."""
    permission_classes = [IsAuthenticated]

    def get(self, request, trip_id):
        trip = get_object_or_404(Trip.objects.select_related("business"), id=trip_id, business__owner=request.user)
        if trip.status not in [Trip.Status.DRAFT, Trip.Status.ASSIGNED]:
            return Response({"detail": "Only Draft or Assigned trips can be assigned."}, status=status.HTTP_400_BAD_REQUEST)

        if trip.quantity_unit == Trip.QuantityUnit.TONNES:
            required_tonnes = trip.load_quantity
        elif trip.quantity_unit == Trip.QuantityUnit.KG:
            required_tonnes = trip.load_quantity / __import__("decimal").Decimal("1000")
        else:
            required_tonnes = trip.load_weight_tonnes

        results = []
        associations = DriverBusiness.objects.filter(
            business=trip.business, status=DriverBusiness.AssociationStatus.ACTIVE
        ).select_related("driver", "driver__user")
        for association in associations:
            driver = association.driver
            if not driver.is_active or not driver.is_registration_ready:
                continue
            vehicles = Vehicle.objects.filter(
                Q(business=trip.business) | Q(owner_driver=driver), is_active=True
            ).distinct()
            eligible_vehicles = []
            for vehicle in vehicles:
                try:
                    validate_vehicle_for_business(vehicle, trip.business, driver)
                    if required_tonnes is None:
                        continue
                    if vehicle.load_capacity_tonnes is None or vehicle.load_capacity_tonnes < required_tonnes:
                        continue
                    conflict = Trip.objects.filter(
                        vehicle=vehicle, status__in=[Trip.Status.ASSIGNED, Trip.Status.IN_PROGRESS],
                        planned_start_datetime__lt=trip.planned_end_datetime,
                        planned_end_datetime__gt=trip.planned_start_datetime,
                    ).exclude(pk=trip.pk).exists()
                    if conflict:
                        continue
                    eligible_vehicles.append({
                        "id": str(vehicle.id), "vehicle_number": vehicle.vehicle_number,
                        "vehicle_type": vehicle.vehicle_type,
                        "load_capacity_tonnes": str(vehicle.load_capacity_tonnes),
                        "ownership": "Business vehicle" if vehicle.business_id == trip.business_id else "Driver-owned vehicle",
                    })
                except ValidationError:
                    continue
            if eligible_vehicles:
                driver_conflict = Trip.objects.filter(
                    driver=driver, status__in=[Trip.Status.ASSIGNED, Trip.Status.IN_PROGRESS],
                    planned_start_datetime__lt=trip.planned_end_datetime,
                    planned_end_datetime__gt=trip.planned_start_datetime,
                ).exclude(pk=trip.pk).exists()
                if not driver_conflict:
                    results.append({
                        "id": str(driver.id),
                        "name": driver.full_name,
                        "vehicles": eligible_vehicles,
                    })
        return Response({"required_capacity_tonnes": str(required_tonnes) if required_tonnes is not None else None, "drivers": results})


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
