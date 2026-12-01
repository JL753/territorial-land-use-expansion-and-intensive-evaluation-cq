import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.ingest.models import DataVersion, PanelRecord, RasterTask, Region
from apps.library.archive import ArchiveStore
from apps.library.legacy_inventory import inventory
from apps.library.legacy_migration import apply_inventory
from apps.library.models import CatalogHead


MODELS = (DataVersion, PanelRecord, Region, RasterTask)


def _counts():
    return {model.__name__: model.objects.count() for model in MODELS}


def _load_declarations(path, ids):
    if not path:
        return {}
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(1024**2 + 1)
        if len(raw) > 1024**2:
            raise ValueError
        data = json.loads(raw)
        if not isinstance(data, dict) or any(key not in ids or not isinstance(value, dict) for key, value in data.items()):
            raise ValueError
    except (OSError, ValueError) as exc:
        raise CommandError("口径文件必须是最多 1 MiB 的 JSON 对象，以旧 DataVersion ID 为键。") from exc
    return data


class Command(BaseCommand):
    help = "核对 Plan 1 历史资料；加 --apply 才将可核验内容归档、重新解析，不改旧表。"

    def add_arguments(self, parser):
        parser.add_argument("--output", default="outputs/library-migration")
        parser.add_argument("--source-root", help="旧上传目录（缺省 MEDIA_ROOT/uploads），只扫描本层文件。")
        parser.add_argument("--declarations", help="人工核验的口径 JSON 文件，以旧 DataVersion ID 为键。")
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--actor", help="执行迁移的现有账号（--apply 必填）。")
        parser.add_argument("--allow-default-db", action="store_true", help="仅经明确许可，对默认 db.sqlite3 执行。")

    def handle(self, *args, **options):
        apply = options["apply"]
        if apply and not options["allow_default_db"] and str(connection.settings_dict["NAME"]) == str(settings.BASE_DIR / "db.sqlite3"):
            raise CommandError("默认库未获迁移许可：请先使用 LAND_DB_PATH 指向验收副本。")
        actor = None
        if apply:
            actor = get_user_model().objects.filter(username=options["actor"] or "", is_active=True).first()
            if actor is None:
                raise CommandError("--apply 需要 --actor 指定现有、有效的本地账号。")
        source = Path(options["source_root"] or Path(settings.MEDIA_ROOT) / "uploads")
        items = inventory(source)
        declarations = _load_declarations(options["declarations"], {str(item.version.pk) for item in items})
        before = _counts()
        if apply:
            rows = apply_inventory(items, store=ArchiveStore(settings.LAND_LIBRARY_ROOT), actor=actor, declarations=declarations)
        else:
            rows = [item.row for item in items]
        head = CatalogHead.objects.get(pk=1)
        report = {
            "mode": "apply" if apply else "report_only", "versions": rows,
            "old_rows_before": before, "old_rows_after": _counts(),
            "current": {"snapshot_id": head.snapshot_id, "revision": head.revision},
        }
        out = Path(options["output"])
        out.mkdir(parents=True, exist_ok=True)
        (out / "library-migration.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        verified = sum(row["source_status"] == "verified" for row in rows)
        text = f"{'归档及重校验' if apply else '仅核对'}：{len(items)} 个旧版本，{verified} 个原件哈希匹配。详见 library-migration.json。"
        self.stdout.write(text)
