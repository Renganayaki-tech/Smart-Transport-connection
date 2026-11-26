from django.urls import path
from .views import TripStatusView

from .views import (
    TripListCreateView,
    TripDetailView,
    TripAssignmentView,
)


urlpatterns = [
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
