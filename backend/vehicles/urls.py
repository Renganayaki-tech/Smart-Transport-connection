from django.urls import path

from .views import (
    VehicleCreateView,
    VehicleListView,
    VehicleDetailView,
)


urlpatterns = [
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
        "<uuid:vehicle_id>/",
        VehicleDetailView.as_view(),
        name="vehicle-detail",
    ),
]
