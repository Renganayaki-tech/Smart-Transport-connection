# Generated for ManiLoad: Permit document/type is optional.
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("vehicles", "0008_insurance_metadata_on_vehicle_document"),
    ]

    operations = [
        migrations.AlterField(
            model_name="vehicle",
            name="permit_type",
            field=models.CharField(
                blank=True,
                choices=[
                    ("NATIONAL", "National"),
                    ("STATE", "State"),
                    ("LOCAL", "Local"),
                    ("GOODS_CARRIAGE", "Goods Carriage"),
                    ("OTHER", "Other"),
                ],
                max_length=20,
            ),
        ),
    ]
