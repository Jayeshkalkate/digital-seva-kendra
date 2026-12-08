from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("coredigital-seva-kendra", "0033_appointment_updated_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="appointment",
            name="notification_consent",
            field=models.BooleanField(
                default=False,
                help_text="Customer opted in to appointment updates and reminders.",
                verbose_name="Allow SMS/WhatsApp updates",
            ),
        ),
        migrations.AddField(
            model_name="application",
            name="notification_consent",
            field=models.BooleanField(
                default=False,
                help_text="Customer opted in to application status updates and reminders.",
                verbose_name="Allow SMS/WhatsApp updates",
            ),
        ),
    ]
