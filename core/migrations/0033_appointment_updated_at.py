from django.db import migrations, models
from django.utils import timezone


def populate_appointment_updated_at(apps, schema_editor):
    Appointment = apps.get_model("coredigital-seva-kendra", "Appointment")
    Appointment.objects.filter(updated_at__isnull=True).update(updated_at=timezone.now())


class Migration(migrations.Migration):
    dependencies = [
        ("coredigital-seva-kendra", "0032_customer_workflows"),
    ]

    operations = [
        migrations.AddField(
            model_name="appointment",
            name="updated_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(populate_appointment_updated_at, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="appointment",
            name="updated_at",
            field=models.DateTimeField(auto_now=True, db_index=True),
        ),
    ]
