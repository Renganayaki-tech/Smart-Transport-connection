from django.urls import path

from .views import (
    VehicleCreateView,
    VehicleListView,
    VehicleDetailView,
    VehicleDocumentListCreateView,
    VehicleDocumentVerificationView,
    VehicleDocumentDownloadView,
    VehicleAssignmentCreateView,
    VehicleAssignmentEndView,
    AdminBusinessVehicleVerificationView,
)


urlpatterns = [
    path("admin/business-vehicles/", AdminBusinessVehicleVerificationView.as_view(), name="admin-business-vehicle-verification"),
    path(
        "assignments/create/",
        VehicleAssignmentCreateView.as_view(),
        name="vehicle-assignment-create",
    ),
    path(
        "assignments/<uuid:assignment_id>/end/",
        VehicleAssignmentEndView.as_view(),
        name="vehicle-assignment-end",
    ),
    path(
        "create/",
        VehicleCreateView.as_view(),
        name="vehicle-create",
    ),

    path(
        "list/",
        VehicleListView.as_view(),
        name="vehicle-list",
    ),

    path(
        "<uuid:vehicle_id>/documents/",
        VehicleDocumentListCreateView.as_view(),
        name="vehicle-document-list-create",
    ),
    path(
        "documents/<uuid:document_id>/verify/",
        VehicleDocumentVerificationView.as_view(),
        name="vehicle-document-verify",
    ),
    path(
        "documents/<uuid:document_id>/download/",
        VehicleDocumentDownloadView.as_view(),
        name="vehicle-document-download",
    ),
    path(
        "<uuid:vehicle_id>/",
        VehicleDetailView.as_view(),
        name="vehicle-detail",
    ),
]
