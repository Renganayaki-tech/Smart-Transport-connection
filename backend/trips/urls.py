from django.urls import path
from .views import TripStatusView
from .views_admin_driver import (
    AdminTripListView, AdminTripDetailView,
    DriverTripListView, DriverTripDetailView,
)

from .views import (
    TripListCreateView,
    TripDetailView,
    TripAssignmentView,
    TripAssignmentOptionsView,
)


urlpatterns = [
    path("admin/", AdminTripListView.as_view(), name="admin-trip-list"),
    path("admin/<uuid:trip_id>/", AdminTripDetailView.as_view(), name="admin-trip-detail"),
    path("driver/", DriverTripListView.as_view(), name="driver-trip-list"),
    path("driver/<uuid:trip_id>/", DriverTripDetailView.as_view(), name="driver-trip-detail"),
    path(
        "",
        TripListCreateView.as_view(),
        name="trip-list-create"
    ),

    path(
        "<uuid:trip_id>/",
        TripDetailView.as_view(),
        name="trip-detail"
    ),

    path(
        "<uuid:trip_id>/assignment-options/",
        TripAssignmentOptionsView.as_view(),
        name="trip-assignment-options"
    ),
    path(
        "<uuid:trip_id>/assign/",
        TripAssignmentView.as_view(),
        name="trip-assign"
    ),
    path(
    "<uuid:trip_id>/status/",
    TripStatusView.as_view(),
    name="trip-status",
),
]
