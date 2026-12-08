from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("coredigital-seva-kendra", "0034_customer_notification_consent"),
    ]

    operations = [
        migrations.AlterField(
            model_name="appointment",
            name="notification_consent",
            field=models.BooleanField(
                default=False,
                help_text="Customer opted in to appointment updates and reminders by SMS.",
                verbose_name="Allow SMS updates",
            ),
        ),
        migrations.AlterField(
            model_name="application",
            name="notification_consent",
            field=models.BooleanField(
                default=False,
                help_text="Customer opted in to application status updates and reminders by SMS.",
                verbose_name="Allow SMS updates",
            ),
        ),
    ]
