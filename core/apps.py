from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    label = "corematoshree"  # Preserve existing model tables and migration history.
    verbose_name = "Digital Seva Services"
