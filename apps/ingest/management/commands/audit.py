import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.ingest.models import DataVersion, PanelRecord


def build_audit_report() -> dict:
    version = DataVersion.objects.filter(kind="panel", status="active").first()
    if version is None:
        return {"error": "没有激活的面板数据版本"}
    records = PanelRecord.objects.filter(version=version)
    issues = []

    for rec in records.iterator():
        vals = {k: getattr(rec, k) for k in ("population_resident", "gdp", "secondary", "primary", "tertiary")}
        missing = [k for k, v in vals.items() if v is None]
        if missing:
            issues.append({"record": str(rec), "type": "缺值", "fields": missing})
        negatives = [k for k, v in vals.items() if v is not None and v < 0]
        if negatives:
            issues.append({"record": str(rec), "type": "负值", "fields": negatives})
        if rec.gdp is not None and rec.gdp > 0 and (
            rec.primary is not None or rec.secondary is not None or rec.tertiary is not None
        ):
            comp = sum(v or 0 for v in (rec.primary, rec.secondary, rec.tertiary))
            if abs(comp - rec.gdp) / rec.gdp > 0.05:
                issues.append({"record": str(rec), "type": "构成和偏差", "gdp": rec.gdp, "comp": comp})
        if rec.gdp is not None and rec.gdp <= 0:
            issues.append({"record": str(rec), "type": "GDP非正", "gdp": rec.gdp})

    type_counts = {}
    for i in issues:
        type_counts[i["type"]] = type_counts.get(i["type"], 0) + 1

    return {
        "version": version.label,
        "version_id": version.pk,
        "kind": version.kind,
        "generated_at": timezone.now().isoformat(),
        "records": records.count(),
        "missing_records": type_counts.get("缺值", 0),
        "composition_issues": type_counts.get("构成和偏差", 0),
        "negative_records": type_counts.get("负值", 0),
        "nonpositive_gdp": type_counts.get("GDP非正", 0),
        "total_issues": len(issues),
        "truncated": len(issues) > 100,
        "issues": issues[:100],
    }


class Command(BaseCommand):
    help = "生成当前激活面板版本的数据审计报告（控制台 + 可选输出目录）"

    def add_arguments(self, parser):
        parser.add_argument("--output", type=str, default="", help="输出目录，写入 JSON 与 Markdown")

    def handle(self, *args, **options):
        report = build_audit_report()
        if "error" in report:
            raise CommandError(report["error"])
        lines = [
            "# 数据审计报告",
            "",
            f"- 版本: {report.get('version')}",
            f"- 记录数: {report.get('records')}",
            f"- 缺值记录: {report.get('missing_records')}",
            f"- 构成和偏差: {report.get('composition_issues')}",
            f"- 负值记录: {report.get('negative_records')}",
            f"- GDP 非正记录: {report.get('nonpositive_gdp')}",
        ]
        for i in report.get("issues", [])[:20]:
            extra = f" {i.get('gdp', '')} {i.get('comp') or ''}".rstrip()
            lines.append(f"- {i['type']}: {i['record']}{extra}")
        if report.get("truncated"):
            lines.append("- （问题列表已截断，完整内容见 JSON 报告）")
        text = "\n".join(lines)
        self.stdout.write(text)
        if options["output"]:
            out = Path(options["output"])
            out.mkdir(parents=True, exist_ok=True)
            (out / "data-audit.md").write_text(text, encoding="utf-8")
            (out / "data-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
