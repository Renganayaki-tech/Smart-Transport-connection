from django.urls import path

from .views import (
    DriverProfileView,
    DriverDocumentListCreateView,
    DriverDocumentVerificationView,
    DriverDocumentDownloadView,
    DriverBusinessListCreateView,
    DriverBusinessApproveView,
    DriverBusinessDeactivateView,
)


urlpatterns = [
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
    path(
        "business-associations/<uuid:association_id>/deactivate/",
        DriverBusinessDeactivateView.as_view(),
        name="driver-business-deactivate",
    ),
]
