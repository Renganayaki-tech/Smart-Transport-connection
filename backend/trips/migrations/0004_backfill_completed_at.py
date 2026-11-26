from django.db import migrations
from django.db.models import F


def backfill_completed_at(apps, schema_editor):
    Trip = apps.get_model("trips", "Trip")

    Trip.objects.filter(
        status="COMPLETED",
        completed_at__isnull=True,
    ).update(
        completed_at=F("updated_at")
    )


class Migration(migrations.Migration):

    dependencies = [
        ("trips", "0003_trip_completed_at"),
    ]

    operations = [
        migrations.RunPython(
            backfill_completed_at,
            migrations.RunPython.noop,
        ),
    ]