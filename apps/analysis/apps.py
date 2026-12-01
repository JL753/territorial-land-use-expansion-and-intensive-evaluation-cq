from django.apps import AppConfig


class AnalysisConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.analysis"

    def ready(self) -> None:
        from apps.analysis import jobs  # noqa: F401 — register the leased worker handlers
