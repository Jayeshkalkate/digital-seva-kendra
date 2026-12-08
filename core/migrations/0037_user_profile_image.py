from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("coredigital-seva-kendra", "0036_indian_palette_icon_color")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="profile_image",
            field=models.ImageField(blank=True, null=True, upload_to="profiles/", verbose_name="Profile Photo"),
        ),
    ]
