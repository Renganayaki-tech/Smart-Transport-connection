from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from trips.models import Trip

from .models import Vehicle
from .serializers import VehicleSerializer


class VehicleCreateView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        serializer = VehicleSerializer(
            data=request.data,
            context={"request": request},
        )

        if serializer.is_valid():

            vehicle = serializer.save()

            return Response(
                {
                    "message": "Vehicle registered successfully.",
                    "vehicle": VehicleSerializer(vehicle).data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


class VehicleListView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        vehicles = Vehicle.objects.filter(
            business__owner=request.user,
            business__is_active=True,
            is_active=True,
        ).select_related("business")

        serializer = VehicleSerializer(
            vehicles,
            many=True,
        )

        return Response(
            {
                "vehicles": serializer.data
            },
            status=status.HTTP_200_OK,
        )


class VehicleDetailView(APIView):

    permission_classes = [IsAuthenticated]

    def get_vehicle(self, request, vehicle_id):

        return get_object_or_404(
            Vehicle,
            id=vehicle_id,
            business__owner=request.user,
            business__is_active=True,
            is_active=True,
        )

    def get(self, request, vehicle_id):

        vehicle = self.get_vehicle(
            request,
            vehicle_id,
        )

        serializer = VehicleSerializer(vehicle)

        return Response(
            {
                "vehicle": serializer.data
            },
            status=status.HTTP_200_OK,
        )

    def put(self, request, vehicle_id):

        vehicle = self.get_vehicle(
            request,
            vehicle_id,
        )

        serializer = VehicleSerializer(
            vehicle,
            data=request.data,
            context={"request": request},
        )

        if serializer.is_valid():

            serializer.save()

            return Response(
                {
                    "message": "Vehicle updated successfully.",
                    "vehicle": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    def patch(self, request, vehicle_id):

        vehicle = self.get_vehicle(
            request,
            vehicle_id,
        )

        serializer = VehicleSerializer(
            vehicle,
            data=request.data,
            partial=True,
            context={"request": request},
        )

        if serializer.is_valid():

            serializer.save()

            return Response(
                {
                    "message": "Vehicle updated successfully.",
                    "vehicle": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    def delete(self, request, vehicle_id):

        with transaction.atomic():

            vehicle = get_object_or_404(
                Vehicle.objects.select_for_update(),
                id=vehicle_id,
                business__owner=request.user,
                business__is_active=True,
                is_active=True,
            )

            has_active_trips = Trip.objects.filter(
                vehicle=vehicle,
                status__in=[
                    Trip.Status.ASSIGNED,
                    Trip.Status.IN_PROGRESS,
                ],
            ).exists()

            if has_active_trips:

                return Response(
                    {
                        "detail": (
                            "This vehicle cannot be deactivated "
                            "while it has Assigned or In Progress trips."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            vehicle.is_active = False
            vehicle.updated_at = timezone.now()

            vehicle.save(
                update_fields=[
                    "is_active",
                    "updated_at",
                ]
            )

        return Response(
            {
                "message": "Vehicle deactivated successfully."
            },
            status=status.HTTP_200_OK,
        )
