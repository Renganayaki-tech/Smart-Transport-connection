from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("drivers", "0005_driverdocument_previous_version"),
    ]

    operations = [
        migrations.AddField(
            model_name="driverdocument",
            name="expiry_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="driverdocument",
            name="licence_classes",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
