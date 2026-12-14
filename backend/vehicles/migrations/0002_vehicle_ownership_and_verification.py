from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0002_business_is_active"),
        ("drivers", "0005_driverdocument_previous_version"),
        ("vehicles", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="vehicle",
            name="business",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="vehicles",
                to="businesses.business",
            ),
        ),
        migrations.AddField(
            model_name="vehicle",
            name="owner_driver",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="owned_vehicles",
                to="drivers.driverprofile",
            ),
        ),
        migrations.AddField(
            model_name="vehicle",
            name="verification_status",
            field=models.CharField(
                choices=[
                    ("PENDING", "Pending"),
                    ("VERIFIED", "Verified"),
                    ("REJECTED", "Rejected"),
                    ("SUSPENDED", "Suspended"),
                ],
                default="PENDING",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="vehicle",
            name="required_licence_class",
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.AddConstraint(
            model_name="vehicle",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("business__isnull", False), ("owner_driver__isnull", True))
                    | models.Q(("business__isnull", True), ("owner_driver__isnull", False))
                ),
                name="vehicle_requires_exactly_one_owner",
            ),
        ),
    ]
