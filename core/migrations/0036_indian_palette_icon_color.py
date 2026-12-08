from django.db import migrations, models

OLD_DEFAULTS = ("#00d4ff", "#00D4FF", "#00b4d8", "#0ea5e9", "#22d3ee")
NEW_DEFAULT = "#ff6600"


def recolor_services(apps, schema_editor):
    """Move services that still use the old cyan/blue default to the saffron default."""
    Service = apps.get_model("coredigital-seva-kendra", "Service")
    Service.objects.filter(icon_color__in=OLD_DEFAULTS).update(icon_color=NEW_DEFAULT)


class Migration(migrations.Migration):

    dependencies = [
        ("coredigital-seva-kendra", "0035_sms_only_notification_consent_labels"),
    ]

    operations = [
        migrations.AlterField(
            model_name="service",
            name="icon_color",
            field=models.CharField(
                default="#ff6600",
                help_text="Hex color for the icon circle (e.g., #ff6b35)",
                max_length=7,
                verbose_name="Icon Color",
            ),
        ),
        migrations.RunPython(recolor_services, migrations.RunPython.noop),
    ]
