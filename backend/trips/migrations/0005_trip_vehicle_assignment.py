from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("trips", "0004_backfill_completed_at"),
        ("vehicles", "0004_vehicleassignment"),
    ]

    operations = [
        migrations.AddField(
            model_name="trip",
            name="vehicle_assignment",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="trips",
                to="vehicles.vehicleassignment",
            ),
        ),
    ]
