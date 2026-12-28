from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("agent", "0003_workbench_trace"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="ModelProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("local_url", models.CharField(max_length=240)),
                ("local_model", models.CharField(max_length=120)),
                ("cloud_enabled", models.BooleanField(default=False)),
                ("cloud_url", models.CharField(max_length=240, blank=True)),
                ("cloud_model", models.CharField(max_length=120, blank=True)),
                ("credential", models.TextField(blank=True, editable=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("updated_by", models.CharField(max_length=150)),
            ],
        ),
        migrations.CreateModel(
            name="ResearchNote",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
                ("run", models.PositiveSmallIntegerField()),
                ("revision", models.PositiveIntegerField(default=0)),
                ("draft", models.TextField(blank=True)),
                ("comments", models.JSONField(default=list)),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("owner", "run"), name="unique_archive_note")]},
        ),
    ]
