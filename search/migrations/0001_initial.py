import django.db.models.deletion
import pgvector.django
from django.db import migrations, models
from pgvector.django import VectorExtension


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        VectorExtension(),
        migrations.CreateModel(
            name="Document",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=255)),
                ("file", models.FileField(upload_to="documents/")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Navbatda"),
                            ("processing", "Qayta ishlanmoqda"),
                            ("ready", "Tayyor"),
                            ("failed", "Xato"),
                        ],
                        default="pending",
                        max_length=12,
                    ),
                ),
                ("error", models.TextField(blank=True)),
                ("pages", models.PositiveIntegerField(default=0)),
                ("chunks_count", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("processing_started_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
        migrations.CreateModel(
            name="Chunk",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("page", models.PositiveIntegerField()),
                ("position", models.PositiveIntegerField(default=0)),
                ("text", models.TextField()),
                ("embedding", pgvector.django.VectorField(dimensions=768)),
                (
                    "document",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="chunks", to="search.document"
                    ),
                ),
            ],
            options={"ordering": ["document_id", "page", "position"]},
        ),
        migrations.AddIndex(
            model_name="chunk",
            index=models.Index(fields=["document", "page"], name="search_chun_documen_6b2a1f_idx"),
        ),
    ]
