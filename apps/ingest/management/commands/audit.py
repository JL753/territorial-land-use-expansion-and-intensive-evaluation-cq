import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.library.audit import build_audit_report
from apps.library.models import CatalogHead, CatalogSnapshot


def render_markdown(report):
    coverage = report["coverage"]
    lines = [
        "# 数据审计报告", "", f"- 资料快照：#{report['snapshot_id']}",
        f"- 覆盖年份：{', '.join(map(str, coverage['years']))}",
        f"- 县 × 区划版本：{coverage['region_editions']}",
        f"- 县年记录数：{report['records']}；选定事实：{report['facts']}",
        f"- 缺值记录：{report['missing_records']}", f"- 同字段多口径记录：{report['duplicate_fields']}",
        f"- 构成和偏差：{report['composition_issues']}（未补零；此项只作初筛，需另核对可比口径）",
        f"- 负值记录：{report['negative_records']}", f"- GDP 非正记录：{report['nonpositive_gdp']}",
        f"- 所选区划和年份的当前待核对冲突：{report['pending_conflicts']}",
        "", "## 异常样本", "",
    ]
    for issue in report["issues"]:
        extra = f"（GDP {issue['gdp']}；构成 {issue['comp']}）" if "comp" in issue else ""
        lines.append(f"- {issue['type']}：{issue['record']}{extra}")
    if report["truncated"]:
        lines.append(f"- 共 {report['total_issues']} 项；样本列表已截断。")
    lines.extend(["", "## 空间口径", "", "- 展示边界坐标：WGS84。以下 CRS 为归档栅格的源坐标系。"])
    for item in report["spatial"]["boundary_editions"]:
        lines.append(f"- 区划版本 #{item['id']}；年代 {item['vintage'] or '未登记'}；摘要 {item['digest']}")
    for item in report["spatial"]["raster_scenes"]:
        lines.append(f"- 栅格场景 #{item['id']}／{item['year']}：{item['crs']}；目标类别 {item['built_class']}")
    lines.extend(["", "## 原件 SHA-256", "", *(f"- {source}" for source in report["source_sha256"])])
    return "\n".join(lines) + "\n"


class Command(BaseCommand):
    help = "审计已发布的当前资料快照，或使用 --snapshot 固定历史快照。"

    def add_arguments(self, parser):
        parser.add_argument("--output", default="", help="输出目录，包含 JSON 与 Markdown")
        parser.add_argument("--snapshot", type=int, help="要审计的快照 ID（默认当前快照）")

    def handle(self, *args, **options):
        snapshot_id = options["snapshot"]
        if snapshot_id is None:
            snapshot = CatalogHead.objects.select_related("snapshot").get(pk=1).snapshot
        elif 0 < snapshot_id < 2**63:
            snapshot = CatalogSnapshot.objects.filter(pk=snapshot_id).first()
        else:
            snapshot = None
        if snapshot is None:
            raise CommandError("所选快照不存在。")
        report = build_audit_report(snapshot)
        if "error" in report:
            raise CommandError(report["error"])
        text = render_markdown(report)
        self.stdout.write(text)
        if options["output"]:
            out = Path(options["output"])
            out.mkdir(parents=True, exist_ok=True)
            (out / "data-audit.md").write_text(text, encoding="utf-8")
            (out / "data-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
