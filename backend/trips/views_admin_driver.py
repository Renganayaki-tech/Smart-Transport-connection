from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from .models import Trip
from .serializers import TripSerializer


class AdminTripListView(APIView):
    """Read-only, platform-wide trip monitoring for trusted staff."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.is_staff:
            return Response({"detail": "Admin access is required."}, status=status.HTTP_403_FORBIDDEN)
        queryset = Trip.objects.select_related(
            "business", "vehicle", "driver", "driver__user", "created_by"
        ).order_by("-created_at")
        trip_status = request.query_params.get("status")
        business_id = request.query_params.get("business")
        search = request.query_params.get("search")
        if trip_status:
            queryset = queryset.filter(status=trip_status)
        if business_id:
            queryset = queryset.filter(business_id=business_id)
        if search:
            from django.db.models import Q
            queryset = queryset.filter(
                Q(customer_name__icontains=search) |
                Q(business__business_name__icontains=search) |
                Q(driver__full_name__icontains=search) |
                Q(vehicle__registration_number__icontains=search) |
                Q(pickup_location__icontains=search) |
                Q(drop_location__icontains=search)
            )
        serializer = TripSerializer(queryset, many=True, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class AdminTripDetailView(APIView):
    """Read-only detail endpoint; no write methods are exposed."""
    permission_classes = [IsAuthenticated]

    def get(self, request, trip_id):
        if not request.user.is_staff:
            return Response({"detail": "Admin access is required."}, status=status.HTTP_403_FORBIDDEN)
        trip = get_object_or_404(
            Trip.objects.select_related("business", "vehicle", "driver", "driver__user", "created_by"),
            id=trip_id,
        )
        return Response(TripSerializer(trip, context={"request": request}).data)


class DriverTripListView(APIView):
    """Drivers can read only trips assigned to their own profile."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        driver = getattr(request.user, "driver_profile", None)
        if driver is None:
            return Response({"detail": "Driver profile not found."}, status=status.HTTP_403_FORBIDDEN)
        queryset = Trip.objects.filter(driver=driver).select_related(
            "business", "vehicle", "driver", "created_by"
        ).order_by("-planned_start_datetime")
        trip_status = request.query_params.get("status")
        if trip_status:
            queryset = queryset.filter(status=trip_status)
        serializer = TripSerializer(queryset, many=True, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class DriverTripDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, trip_id):
        driver = getattr(request.user, "driver_profile", None)
        if driver is None:
            return Response({"detail": "Driver profile not found."}, status=status.HTTP_403_FORBIDDEN)
        trip = get_object_or_404(
            Trip.objects.filter(driver=driver).select_related("business", "vehicle", "driver"),
            id=trip_id,
        )
        return Response(TripSerializer(trip, context={"request": request}).data)
