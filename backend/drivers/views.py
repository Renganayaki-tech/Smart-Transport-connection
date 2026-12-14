import os
import mimetypes
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    DriverProfile,
    DriverDocument,
    DriverBusiness,
)
from trips.models import Trip

from .serializers import (
    DriverProfileSerializer,
    DriverDocumentSerializer,
    DriverDocumentVerificationSerializer,
    DriverBusinessCreateSerializer,
    DriverBusinessReadSerializer,
)
from vehicles.models import Vehicle
from businesses.models import Business
from vehicles.serializers import VehicleDocumentSerializer


class DriverProfileView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_object_or_404(
            DriverProfile,
            user=request.user,
        )

        serializer = DriverProfileSerializer(profile)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    def post(self, request):

        if DriverProfile.objects.filter(user=request.user).exists():
            return Response(
                {
                    "detail": "Driver profile already exists."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = DriverProfileSerializer(
            data=request.data,
            context={"request": request},
        )

        if serializer.is_valid():
            serializer.save()

            return Response(
                serializer.data,
                status=status.HTTP_201_CREATED,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    def patch(self, request):

        profile = get_object_or_404(
            DriverProfile,
            user=request.user,
        )

        serializer = DriverProfileSerializer(
            profile,
            data=request.data,
            partial=True,
            context={"request": request},
        )

        if serializer.is_valid():
            serializer.save()

            return Response(
                serializer.data,
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


class DriverDocumentListCreateView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        profile = get_object_or_404(
            DriverProfile,
            user=request.user,
        )

        documents = DriverDocument.objects.filter(
            driver=profile
        ).order_by("-uploaded_at")

        serializer = DriverDocumentSerializer(
            documents,
            many=True,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    def post(self, request):

        serializer = DriverDocumentSerializer(
            data=request.data,
            context={"request": request},
        )

        if serializer.is_valid():
            document = serializer.save()

            response_serializer = DriverDocumentSerializer(
                document
            )

            return Response(
                response_serializer.data,
                status=status.HTTP_201_CREATED,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


class DriverDocumentVerificationView(APIView):

    permission_classes = [IsAuthenticated, IsAdminUser]

    def patch(self, request, document_id):

        document = get_object_or_404(
            DriverDocument,
            id=document_id,
        )

        serializer = DriverDocumentVerificationSerializer(
            document,
            data=request.data,
            partial=True,
            context={"request": request},
        )

        if serializer.is_valid():
            serializer.save()

            response_serializer = DriverDocumentSerializer(
                document
            )

            return Response(
                response_serializer.data,
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )



class DriverDocumentDownloadView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):

        # Staff can download documents belonging to any driver.
        if request.user.is_staff:
            document = get_object_or_404(
                DriverDocument,
                id=document_id,
            )

        # Ordinary drivers can download only their own documents.
        else:
            document = get_object_or_404(
                DriverDocument,
                id=document_id,
                driver__user=request.user,
            )

        try:
            document_file = document.document_file.open("rb")
        except (FileNotFoundError, OSError):
            raise Http404("Document file not found.")

        filename = os.path.basename(
            document.document_file.name
        )

        content_type, _ = mimetypes.guess_type(filename)

        response = FileResponse(
            document_file,
            as_attachment=True,
            filename=filename,
            content_type=content_type or "application/octet-stream",
        )

        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"

        return response



class DriverBusinessListCreateView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        associations = DriverBusiness.objects.filter(
            driver__user=request.user
        ) | DriverBusiness.objects.filter(
            business__owner=request.user
        )

        associations = associations.select_related(
            "business",
            "driver",
            "approved_by",
        ).distinct()

        serializer = DriverBusinessReadSerializer(
            associations,
            many=True,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    def post(self, request):

        serializer = DriverBusinessCreateSerializer(
            data=request.data,
            context={"request": request},
        )

        if serializer.is_valid():
            association = serializer.save()

            response_serializer = DriverBusinessReadSerializer(
                association
            )

            return Response(
                response_serializer.data,
                status=status.HTTP_201_CREATED,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


class DriverBusinessApproveView(APIView):

    permission_classes = [IsAuthenticated]

    def patch(self, request, association_id):

        with transaction.atomic():

            association = get_object_or_404(
                DriverBusiness.objects.select_for_update(),
                id=association_id,
                business__owner=request.user,
            )

            if association.initiated_by != DriverBusiness.InitiatedBy.DRIVER:
                return Response({"detail": "Business-owner hiring invitations must be accepted by the invited driver."}, status=status.HTTP_400_BAD_REQUEST)

            if association.status != DriverBusiness.AssociationStatus.PENDING:
                return Response(
                    {
                        "detail": "Only pending associations can be approved."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not association.business.is_active:
                return Response(
                    {
                        "detail": "An inactive business cannot approve drivers."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not association.driver.is_active:
                return Response(
                    {
                        "detail": "An inactive driver cannot be approved."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not association.driver.is_registration_ready:
                return Response(
                    {
                        "detail": (
                            "The driver must have a verified driving licence "
                            "and at least one verified identity document."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            association.status = DriverBusiness.AssociationStatus.ACTIVE
            association.join_date = timezone.localdate()
            association.approved_by = request.user
            association.approved_at = timezone.now()

            association.save()

        response_serializer = DriverBusinessReadSerializer(
            association
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )

class DriverBusinessDeactivateView(APIView):

    permission_classes = [IsAuthenticated]

    def patch(self, request, association_id):

        # Step 1: Validate the reason supplied by the owner.
        reason = request.data.get("status_reason")

        if not isinstance(reason, str) or not reason.strip():
            return Response(
                {
                    "status_reason": (
                        "Please provide a reason for deactivating "
                        "this association."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        reason = reason.strip()

        with transaction.atomic():

            # Step 2: Lock the association.
            # Only its business owner can deactivate it.
            association = get_object_or_404(
                DriverBusiness.objects.select_for_update(),
                id=association_id,
                business__owner=request.user,
            )

            # Step 3: Prevent repeated deactivation.
            if association.status == DriverBusiness.AssociationStatus.INACTIVE:
                return Response(
                    {
                        "detail": "This association is already inactive."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Step 4: Check for active trips.
            has_active_trips = Trip.objects.filter(
                business_id=association.business_id,
                driver_id=association.driver_id,
                status__in=[
                    Trip.Status.ASSIGNED,
                    Trip.Status.IN_PROGRESS,
                ],
            ).exists()

            if has_active_trips:
                return Response(
                    {
                        "detail": (
                            "This driver association cannot be deactivated "
                            "while the driver has Assigned or In Progress "
                            "trips with this business."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Step 5: Deactivate the association.
            association.status = DriverBusiness.AssociationStatus.INACTIVE
            association.status_reason = reason

            association.save()

        # Step 6: Return the updated association.
        response_serializer = DriverBusinessReadSerializer(
            association
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )

class VerifiedDriverDirectoryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Only active drivers whose latest required documents are verified.
        if not Business.objects.filter(owner=request.user, is_active=True).exists():
            return Response({"detail": "Only active business owners can search the verified driver directory."}, status=status.HTTP_403_FORBIDDEN)
        profiles = DriverProfile.objects.filter(is_active=True).select_related("user")
        results = []
        for profile in profiles:
            if profile.is_registration_ready:
                results.append({"id": str(profile.id), "full_name": profile.full_name})
        search = request.query_params.get("search", "").strip().lower()
        if search:
            results = [item for item in results if search in item["full_name"].lower()]
        return Response(results, status=status.HTTP_200_OK)


class DriverBusinessRejectView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, association_id):
        reason = request.data.get("status_reason")
        if not isinstance(reason, str) or not reason.strip():
            return Response({"status_reason": "Please provide a rejection reason."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            association = get_object_or_404(
                DriverBusiness.objects.select_for_update(),
                id=association_id,
                business__owner=request.user,
            )
            if association.status != DriverBusiness.AssociationStatus.PENDING:
                return Response({"detail": "Only pending associations can be rejected."}, status=status.HTTP_400_BAD_REQUEST)
            if association.initiated_by != DriverBusiness.InitiatedBy.DRIVER:
                return Response({"detail": "Only driver-initiated requests can be rejected here."}, status=status.HTTP_400_BAD_REQUEST)
            association.status = DriverBusiness.AssociationStatus.REJECTED
            association.status_reason = reason.strip()
            association.save()
        return Response(DriverBusinessReadSerializer(association).data, status=status.HTTP_200_OK)


class DriverHiringInvitationResponseView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, association_id):
        action = request.data.get("action")
        reason = request.data.get("status_reason", "")
        if action not in ("ACCEPT", "REJECT"):
            return Response({"action": "Use ACCEPT or REJECT."}, status=status.HTTP_400_BAD_REQUEST)
        if action == "REJECT" and (not isinstance(reason, str) or not reason.strip()):
            return Response({"status_reason": "Please provide a rejection reason."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            association = get_object_or_404(
                DriverBusiness.objects.select_for_update(),
                id=association_id,
                driver__user=request.user,
                initiated_by=DriverBusiness.InitiatedBy.BUSINESS_OWNER,
            )
            if association.status != DriverBusiness.AssociationStatus.PENDING:
                return Response({"detail": "This invitation is no longer pending."}, status=status.HTTP_400_BAD_REQUEST)
            if action == "REJECT":
                association.status = DriverBusiness.AssociationStatus.REJECTED
                association.status_reason = reason.strip()
            else:
                if not association.driver.is_registration_ready:
                    return Response({"detail": "Your driver documents must remain verified to accept this invitation."}, status=status.HTTP_400_BAD_REQUEST)
                association.status = DriverBusiness.AssociationStatus.ACTIVE
                association.join_date = timezone.localdate()
                association.approved_by = association.business.owner
                association.approved_at = timezone.now()
                association.status_reason = ""
            association.save()
        return Response(DriverBusinessReadSerializer(association).data, status=status.HTTP_200_OK)


class AdminDriverListView(APIView):
    """Return driver profiles, driver documents, vehicles and vehicle documents for staff review."""

    permission_classes = [IsAuthenticated, IsAdminUser]

    def get(self, request):
        profiles = (
            DriverProfile.objects
            .select_related("user")
            .prefetch_related("documents", "owned_vehicles__documents")
            .order_by("created_at")
        )

        result = []

        for profile in profiles:
            documents = profile.documents.all().order_by(
                "-uploaded_at", "-pk"
            )

            vehicles = profile.owned_vehicles.all().order_by(
                "-created_at"
            )

            vehicle_data = []

            for vehicle in vehicles:
                vehicle_documents = vehicle.documents.all().order_by(
                    "-uploaded_at", "-pk"
                )

                vehicle_data.append({
                    "id": str(vehicle.id),
                    "vehicle_number": vehicle.vehicle_number,
                    "vehicle_type": vehicle.vehicle_type,
                    "verification_status": vehicle.verification_status,
                    "load_capacity_tonnes": vehicle.load_capacity_tonnes,
                    "permit_type": vehicle.permit_type,
                    "documents": VehicleDocumentSerializer(
                        vehicle_documents,
                        many=True
                    ).data,
                })

            result.append({
                "id": str(profile.id),
                "full_name": profile.full_name,
                "phone_number": profile.user.phone_number,
                "email": profile.user.email,
                "is_active": profile.is_active,
                "is_registration_ready": profile.is_registration_ready,
                "created_at": profile.created_at,

                # Driver documents
                "documents": DriverDocumentSerializer(
                    documents,
                    many=True
                ).data,

                # Driver-owned vehicles and their documents
                "vehicles": vehicle_data,
            })

        return Response(result, status=status.HTTP_200_OK)