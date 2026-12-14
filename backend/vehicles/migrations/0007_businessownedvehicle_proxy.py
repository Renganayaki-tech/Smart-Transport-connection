from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("vehicles", "0006_remove_vehicleassignment_one_active_vehicle_per_driver_business_and_more")]
    operations = [migrations.CreateModel(name="BusinessOwnedVehicle", fields=[], options={"proxy": True, "verbose_name": "Business Vehicle", "verbose_name_plural": "Business Vehicles"}, bases=("vehicles.vehicle",))]
