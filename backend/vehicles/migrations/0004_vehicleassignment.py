import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("drivers", "0005_driverdocument_previous_version"),
        ("vehicles", "0003_vehicledocument"),
    ]

    operations = [
        migrations.CreateModel(
            name="VehicleAssignment",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("status", models.CharField(choices=[("PENDING", "Pending"), ("ACTIVE", "Active"), ("REJECTED", "Rejected"), ("ENDED", "Ended")], default="PENDING", max_length=10)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("ended_at", models.DateTimeField(blank=True, null=True)),
                ("status_reason", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="approved_vehicle_assignments", to=settings.AUTH_USER_MODEL)),
                ("requested_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="requested_vehicle_assignments", to=settings.AUTH_USER_MODEL)),
                ("driver_business", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="vehicle_assignments", to="drivers.driverbusiness")),
                ("vehicle", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments", to="vehicles.vehicle")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddConstraint(
            model_name="vehicleassignment",
            constraint=models.UniqueConstraint(condition=models.Q(("status", "ACTIVE")), fields=("driver_business",), name="one_active_vehicle_per_driver_business"),
        ),
    ]
