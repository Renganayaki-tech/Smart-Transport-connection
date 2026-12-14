import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('businesses', '0002_business_is_active'),
        ('trips', '0006_trip_load_weight_tonnes'),
        ('expenses', '0002_alter_expense_category'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ExpenseClaim',
            fields=[
                ('id', models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ('expense_date', models.DateField()),
                ('payment_method', models.CharField(max_length=20, choices=[('CASH', 'Cash'), ('UPI', 'UPI'), ('CARD', 'Card'), ('BANK_TRANSFER', 'Bank Transfer'), ('OTHER', 'Other')])),
                ('status', models.CharField(max_length=10, default='PENDING', choices=[('PENDING', 'Pending review'), ('APPROVED', 'Approved'), ('REJECTED', 'Rejected'), ('WITHDRAWN', 'Withdrawn')])),
                ('reviewed_at', models.DateTimeField(null=True, blank=True)),
                ('rejection_reason', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('business', models.ForeignKey(to='businesses.business', on_delete=django.db.models.deletion.PROTECT, related_name='expense_claims')),
                ('trip', models.ForeignKey(to='trips.trip', on_delete=django.db.models.deletion.PROTECT, related_name='expense_claims')),
                ('submitted_by', models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, related_name='expense_claims')),
                ('reviewed_by', models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, related_name='reviewed_expense_claims', null=True, blank=True)),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.AddField(
            model_name='expense',
            name='claim',
            field=models.ForeignKey(to='expenses.expenseclaim', on_delete=django.db.models.deletion.PROTECT, related_name='items', null=True, blank=True),
        ),
    ]
