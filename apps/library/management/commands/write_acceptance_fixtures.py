from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.library.tests.fixtures import write_acceptance_fixtures


class Command(BaseCommand):
    help = "生成合成验收原件和手算真值；不读取或导入现有资料。"
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True, type=Path, help="新目录或空目录")

    def handle(self, *args, **options):
        try:
            write_acceptance_fixtures(Path(options["output"]))
        except (OSError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write("已生成合成验收原件与 manifest.json。")
