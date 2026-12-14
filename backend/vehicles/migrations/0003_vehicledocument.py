import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("vehicles", "0002_vehicle_ownership_and_verification"),
    ]

    operations = [
        migrations.CreateModel(
            name="VehicleDocument",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("document_type", models.CharField(choices=[("RC", "Registration Certificate"), ("INSURANCE", "Insurance"), ("PERMIT", "Permit"), ("OWNERSHIP_AUTHORIZATION", "Ownership Authorization")], max_length=30)),
                ("document_file", models.FileField(upload_to="vehicle_documents/")),
                ("expiry_date", models.DateField(blank=True, null=True)),
                ("verification_status", models.CharField(choices=[("PENDING", "Pending"), ("VERIFIED", "Verified"), ("REJECTED", "Rejected")], default="PENDING", max_length=10)),
                ("uploaded_at", models.DateTimeField(auto_now_add=True)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("rejection_reason", models.TextField(blank=True)),
                ("previous_version", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="newer_versions", to="vehicles.vehicledocument")),
                ("vehicle", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="documents", to="vehicles.vehicle")),
                ("verified_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="verified_vehicle_documents", to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
