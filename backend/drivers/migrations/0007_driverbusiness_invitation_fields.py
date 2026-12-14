from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("drivers", "0006_driverdocument_licence_metadata"), ("vehicles", "0002_vehicle_ownership_and_verification")]
    operations = [
        migrations.AddField(model_name="driverbusiness", name="initiated_by", field=models.CharField(choices=[("DRIVER", "Driver request"), ("BUSINESS_OWNER", "Hiring invitation")], default="DRIVER", max_length=20)),
        migrations.AddField(model_name="driverbusiness", name="invited_vehicle", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="driver_hiring_invitations", to="vehicles.vehicle")),
        migrations.AlterField(model_name="driverbusiness", name="status", field=models.CharField(choices=[("PENDING", "Pending"), ("ACTIVE", "Active"), ("INACTIVE", "Inactive"), ("REJECTED", "Rejected")], default="PENDING", max_length=10)),
    ]
