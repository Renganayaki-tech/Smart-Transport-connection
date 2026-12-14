from django.conf import settings
from django.db import migrations, models
from django.db.models import Count


def populate_active_guard(apps, schema_editor):
    VehicleAssignment = apps.get_model("vehicles", "VehicleAssignment")
    database = schema_editor.connection.alias

    duplicates = (
        VehicleAssignment.objects.using(database)
        .filter(status="ACTIVE")
        .values("driver_business_id")
        .annotate(total=Count("id"))
        .filter(total__gt=1)
    )

    if duplicates.exists():
        duplicate_ids = list(duplicates)
        raise RuntimeError(
            "Duplicate active vehicle assignments exist. "
            "Resolve these before migrating: "
            f"{duplicate_ids}"
        )

    VehicleAssignment.objects.using(database).filter(
        status="ACTIVE"
    ).update(active_guard="ACTIVE")


class Migration(migrations.Migration):

    dependencies = [
        ("drivers", "0006_driverdocument_licence_metadata"),
        ("vehicles", "0005_vehicle_review_metadata"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="vehicleassignment",
            name="one_active_vehicle_per_driver_business",
        ),
        migrations.AddField(
            model_name="vehicleassignment",
            name="active_guard",
            field=models.CharField(
                blank=True,
                editable=False,
                max_length=6,
                null=True,
            ),
        ),
        migrations.RunPython(
            populate_active_guard,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name="vehicleassignment",
            constraint=models.UniqueConstraint(
                fields=("driver_business", "active_guard"),
                name="one_active_vehicle_per_driver_business",
            ),
        ),
    ]
