from django.db import migrations, models


def copy_legacy_insurance_metadata(apps, schema_editor):
    Vehicle = apps.get_model("vehicles", "Vehicle")
    VehicleDocument = apps.get_model("vehicles", "VehicleDocument")
    alias = schema_editor.connection.alias

    for vehicle in Vehicle.objects.using(alias).exclude(
        insurance_provider="", insurance_policy_number="", insurance_expiry_date__isnull=True
    ).iterator():
        latest_insurance = (
            VehicleDocument.objects.using(alias)
            .filter(vehicle_id=vehicle.pk, document_type="INSURANCE")
            .order_by("-uploaded_at", "-pk")
            .first()
        )
        if latest_insurance:
            latest_insurance.insurance_provider = vehicle.insurance_provider or ""
            latest_insurance.insurance_policy_number = vehicle.insurance_policy_number or ""
            if not latest_insurance.expiry_date:
                latest_insurance.expiry_date = vehicle.insurance_expiry_date
            latest_insurance.save(update_fields=[
                "insurance_provider", "insurance_policy_number", "expiry_date"
            ])


class Migration(migrations.Migration):
    dependencies = [
        ("vehicles", "0007_businessownedvehicle_proxy"),
    ]

    operations = [
        migrations.AddField(
            model_name="vehicledocument",
            name="insurance_provider",
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.AddField(
            model_name="vehicledocument",
            name="insurance_policy_number",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.RunPython(copy_legacy_insurance_metadata, migrations.RunPython.noop),
    ]
