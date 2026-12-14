from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser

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
            Q(business__owner=request.user, business__is_active=True)
            | Q(owner_driver__user=request.user),
            is_active=True,
        ).select_related("business", "owner_driver")

        # Reconcile legacy business vehicle statuses against their latest required
        # document versions whenever the owner loads the vehicle list.
        from .services import synchronize_vehicle_document_status
        for vehicle in vehicles:
            if vehicle.business_id:
                synchronize_vehicle_document_status(vehicle)
                vehicle.refresh_from_db()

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

        queryset = Vehicle.objects.filter(
            Q(business__owner=request.user, business__is_active=True)
            | Q(owner_driver__user=request.user),
            is_active=True,
        )
        return get_object_or_404(queryset, id=vehicle_id)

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

            queryset = Vehicle.objects.select_for_update().filter(
                Q(business__owner=request.user, business__is_active=True)
                | Q(owner_driver__user=request.user),
                is_active=True,
            )
            vehicle = get_object_or_404(queryset, id=vehicle_id)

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


class VehicleDocumentListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get_vehicle(self, request, vehicle_id):
        queryset = Vehicle.objects.filter(
            Q(business__owner=request.user, business__is_active=True)
            | Q(owner_driver__user=request.user),
        )
        return get_object_or_404(queryset, id=vehicle_id)

    def get(self, request, vehicle_id):
        from .models import VehicleDocument
        from .serializers import VehicleDocumentSerializer
        vehicle = self.get_vehicle(request, vehicle_id)
        all_documents = VehicleDocument.objects.filter(vehicle=vehicle).order_by("-uploaded_at", "-pk")
        if request.query_params.get("history") == "1":
            documents = all_documents
        else:
            # Default driver-facing document section shows the current version
            # of each type only. Add ?history=1 to retrieve older versions.
            latest_ids = []
            for document_type in VehicleDocument.DocumentType.values:
                latest = all_documents.filter(document_type=document_type).first()
                if latest:
                    latest_ids.append(latest.pk)
            documents = all_documents.filter(pk__in=latest_ids).order_by("document_type")
        return Response(VehicleDocumentSerializer(documents, many=True).data, status=status.HTTP_200_OK)

    def post(self, request, vehicle_id):
        from .serializers import VehicleDocumentSerializer
        vehicle = self.get_vehicle(request, vehicle_id)

        serializer = VehicleDocumentSerializer(
            data=request.data, context={"request": request, "vehicle": vehicle},
        )
        serializer.is_valid(raise_exception=True)
        document = serializer.save()
        return Response(VehicleDocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class VehicleDocumentVerificationView(APIView):
    permission_classes = [IsAuthenticated, IsAdminUser]

    def patch(self, request, document_id):
        from .models import VehicleDocument
        from .serializers import VehicleDocumentSerializer, VehicleDocumentVerificationSerializer
        document = get_object_or_404(VehicleDocument, id=document_id)
        serializer = VehicleDocumentVerificationSerializer(
            document, data=request.data, partial=True, context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(VehicleDocumentSerializer(document).data, status=status.HTTP_200_OK)


class VehicleDocumentDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        import mimetypes
        import os
        from django.http import FileResponse, Http404
        from .models import VehicleDocument
        if request.user.is_staff:
            document = get_object_or_404(VehicleDocument, id=document_id)
        else:
            document = get_object_or_404(
                VehicleDocument.objects.filter(
                    Q(vehicle__business__owner=request.user, vehicle__business__is_active=True)
                    | Q(vehicle__owner_driver__user=request.user)
                ), id=document_id,
            )
        try:
            document_file = document.document_file.open("rb")
        except (FileNotFoundError, OSError):
            raise Http404("Document file not found.")
        filename = os.path.basename(document.document_file.name)
        content_type, _ = mimetypes.guess_type(filename)
        response = FileResponse(
            document_file, as_attachment=True, filename=filename,
            content_type=content_type or "application/octet-stream",
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


class VehicleAssignmentCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError as DRFValidationError
        from .models import VehicleAssignment
        from .services import create_vehicle_assignment

        vehicle_id = request.data.get("vehicle")
        driver_business_id = request.data.get("driver_business")
        if not vehicle_id or not driver_business_id:
            return Response(
                {"detail": "Both vehicle and driver_business are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            assignment = create_vehicle_assignment(
                owner=request.user,
                vehicle_id=vehicle_id,
                driver_business_id=driver_business_id,
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "id": str(assignment.id),
                "vehicle": str(assignment.vehicle_id),
                "driver_business": str(assignment.driver_business_id),
                "status": assignment.status,
                "approved_at": assignment.approved_at,
            },
            status=status.HTTP_201_CREATED,
        )


class VehicleAssignmentEndView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, assignment_id):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .services import end_vehicle_assignment

        try:
            assignment = end_vehicle_assignment(
                owner=request.user,
                assignment_id=assignment_id,
                reason=request.data.get("reason", ""),
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"id": str(assignment.id), "status": assignment.status},
            status=status.HTTP_200_OK,
        )


class AdminBusinessVehicleVerificationView(APIView):
    """Return business owners grouped with their business-owned vehicles and documents."""

    permission_classes = [IsAuthenticated, IsAdminUser]

    def get(self, request):
        from businesses.models import Business
        from .models import VehicleDocument
        from .serializers import VehicleDocumentSerializer

        businesses = (
            Business.objects.select_related("owner")
            .prefetch_related("vehicles__documents")
            .filter(vehicles__business__isnull=False, vehicles__owner_driver__isnull=True)
            .distinct().order_by("business_name")
        )
        result = []
        for business in businesses:
            vehicles = business.vehicles.filter(owner_driver__isnull=True).order_by("-created_at")
            vehicle_data = []
            for vehicle in vehicles:
                docs = vehicle.documents.all().order_by("-uploaded_at", "-pk")
                vehicle_data.append({
                    "id": str(vehicle.id),
                    "vehicle_number": vehicle.vehicle_number,
                    "vehicle_type": vehicle.vehicle_type,
                    "other_vehicle_type": vehicle.other_vehicle_type,
                    "load_capacity_tonnes": vehicle.load_capacity_tonnes,
                    "permit_type": vehicle.permit_type,
                    "other_permit_type": vehicle.other_permit_type,
                    "is_active": vehicle.is_active,
                    "verification_status": vehicle.verification_status,
                    "verification_reason": vehicle.verification_reason,
                    "reviewed_at": vehicle.reviewed_at,
                    "created_at": vehicle.created_at,
                    "documents": VehicleDocumentSerializer(docs, many=True).data,
                })
            result.append({
                "id": str(business.id),
                "business_name": business.business_name,
                "phone_number": business.phone_number,
                "email": business.email,
                "address": business.address,
                "city": business.city,
                "state": business.state,
                "pincode": business.pincode,
                "owner_name": getattr(business.owner, "full_name", "") or business.owner.get_full_name(),
                "owner_phone": getattr(business.owner, "phone_number", ""),
                "owner_email": business.owner.email,
                "vehicles": vehicle_data,
            })
        return Response(result, status=status.HTTP_200_OK)
