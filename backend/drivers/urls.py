from django.urls import path

from .views import (
    DriverProfileView,
    AdminDriverListView,
    DriverDocumentListCreateView,
    DriverDocumentVerificationView,
    DriverDocumentDownloadView,
    DriverBusinessListCreateView,
    DriverBusinessApproveView,
    DriverBusinessDeactivateView,
    VerifiedDriverDirectoryView,
    DriverBusinessRejectView,
    DriverHiringInvitationResponseView,
)


urlpatterns = [
    path("admin/drivers/", AdminDriverListView.as_view(), name="admin-driver-list"),
    path(
        "profile/",
        DriverProfileView.as_view(),
        name="driver-profile",
    ),
    path(
        "documents/",
        DriverDocumentListCreateView.as_view(),
        name="driver-documents",
    ),
    path(
        "documents/<uuid:document_id>/verify/",
        DriverDocumentVerificationView.as_view(),
        name="driver-document-verify",
    ),
    path(
        "documents/<uuid:document_id>/download/",
        DriverDocumentDownloadView.as_view(),
        name="driver-document-download",
    ),
    path(
        "business-associations/",
        DriverBusinessListCreateView.as_view(),
        name="driver-business-associations",
    ),
    path(
        "business-associations/<uuid:association_id>/approve/",
        DriverBusinessApproveView.as_view(),
        name="driver-business-approve",
    ),
    path("verified-directory/", VerifiedDriverDirectoryView.as_view(), name="verified-driver-directory"),
    path("business-associations/<uuid:association_id>/reject/", DriverBusinessRejectView.as_view(), name="driver-business-reject"),
    path("business-associations/<uuid:association_id>/invitation-response/", DriverHiringInvitationResponseView.as_view(), name="driver-hiring-invitation-response"),
    path(
        "business-associations/<uuid:association_id>/deactivate/",
        DriverBusinessDeactivateView.as_view(),
        name="driver-business-deactivate",
    ),
]
