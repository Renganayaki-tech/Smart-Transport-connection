from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("trips", "0005_trip_vehicle_assignment")]
    operations = [
        migrations.AddField(
            model_name="trip", name="load_weight_tonnes",
            field=models.DecimalField(blank=True, decimal_places=3, max_digits=10, null=True),
        ),
    ]
