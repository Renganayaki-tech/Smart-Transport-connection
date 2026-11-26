from django.contrib import admin
from django.urls import path, include


urlpatterns = [
    path("admin/", admin.site.urls),

    path(
        "api/accounts/",
        include("accounts.urls"),
    ),

    path(
        "api/businesses/",
        include("businesses.urls"),
    ),

    path(
        "api/vehicles/",
        include("vehicles.urls"),
    ),

    path(
        "api/drivers/",
        include("drivers.urls"),
    ),

    path(
        "api/trips/",
        include("trips.urls"),
    ),

    path(
        "api/expenses/",
        include("expenses.urls"),
    ),

    path(
        "api/financials/",
         include("financials.urls")),

    path(
        "api/dashboard/",
        include("dashboard.urls"),
    ),
]
