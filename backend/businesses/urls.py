from django.urls import path

from .views import (
    BusinessCreateView,
    BusinessListView,
    BusinessDetailView,
    BusinessDirectoryView,
)


urlpatterns = [

    path(
        "create/",
        BusinessCreateView.as_view(),
        name="business-create",
    ),

    path(
        "list/",
        BusinessListView.as_view(),
        name="business-list",
    ),

    path(
        "<uuid:business_id>/",
        BusinessDetailView.as_view(),
        name="business-detail",
    ),
    path(
        "directory/",
        BusinessDirectoryView.as_view(),
        name="business-directory",
    ),

]
