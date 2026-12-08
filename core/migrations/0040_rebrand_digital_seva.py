from django.db import migrations
import re


def rebrand_business_info(apps, schema_editor):
    BusinessInfo = apps.get_model("coredigital-seva-kendra", "BusinessInfo")
    for info in BusinessInfo.objects.all().iterator():
        changed = []
        if "digital-seva-kendra" in (info.business_name or "").lower():
            info.business_name = "Digital Seva Kendra"
            changed.append("business_name")
        if "digital-seva-kendra" in (info.welcome_message or "").lower():
            info.welcome_message = re.sub("digital-seva-kendra", "Digital Seva Kendra", info.welcome_message, flags=re.IGNORECASE)
            changed.append("welcome_message")
        # The project now uses one code-managed static logo everywhere.
        if info.logo:
            info.logo = ""
            changed.append("logo")
        if changed:
            info.save(update_fields=changed)


class Migration(migrations.Migration):
    dependencies = [("coredigital-seva-kendra", "0039_alter_appointment_updated_at")]
    operations = [migrations.RunPython(rebrand_business_info, migrations.RunPython.noop)]
