import re
from django.db import migrations


LEGACY_BRAND = re.compile(r"matoshree(?:\s+cyber\s+cafe)?|matoshri", re.IGNORECASE)


def remove_legacy_business_brand(apps, schema_editor):
    """Remove the retired business name from administrator-configured site branding."""
    BusinessInfo = apps.get_model("core", "BusinessInfo")
    for info in BusinessInfo.objects.all().iterator():
        changed = []

        if LEGACY_BRAND.search(info.business_name or ""):
            info.business_name = "Digital Seva Kendra"
            changed.append("business_name")

        if LEGACY_BRAND.search(info.welcome_message or ""):
            info.welcome_message = LEGACY_BRAND.sub("Digital Seva Kendra", info.welcome_message)
            changed.append("welcome_message")

        if info.logo:
            info.logo = ""
            changed.append("logo")

        if changed:
            info.save(update_fields=changed)


class Migration(migrations.Migration):
    dependencies = [("core", "0040_rebrand_digital_seva")]

    operations = [
        migrations.RunPython(remove_legacy_business_brand, migrations.RunPython.noop),
    ]
