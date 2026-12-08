import core.storage
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("coredigital-seva-kendra", "0031_socialidentity_ratelimitbucket_document_encryption"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="JobFeedSnapshot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("payload", models.JSONField(blank=True, default=list)),
                ("fetched_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "Job feed snapshot", "verbose_name_plural": "Job feed snapshots"},
        ),
        migrations.CreateModel(
            name="CustomerDocument",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("category", models.CharField(blank=True, max_length=80)),
                ("file", models.FileField(storage=core.storage.EncryptedDocumentStorage(), upload_to="customer-locker/%Y/%m/%d/")),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="locker_documents", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(
            model_name="customerdocument",
            index=models.Index(fields=["user", "category", "created_at"], name="locker_user_cat_date_idx"),
        ),
        migrations.CreateModel(
            name="FormCompletionMetric",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("elapsed_seconds", models.PositiveIntegerField()),
                ("used_ocr", models.BooleanField(default=False, db_index=True)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("service", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="coredigital-seva-kendra.service")),
                ("user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(
            model_name="formcompletionmetric",
            index=models.Index(fields=["used_ocr", "created_at"], name="form_metric_ocr_date_idx"),
        ),
        migrations.CreateModel(
            name="NotificationDispatchLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key", models.CharField(max_length=190, unique=True)),
                ("channel", models.CharField(blank=True, max_length=20)),
                ("status", models.CharField(default="pending", max_length=20)),
                ("provider_message_id", models.CharField(blank=True, max_length=120)),
                ("error", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
