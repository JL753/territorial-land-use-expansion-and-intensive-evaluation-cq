import json
from pathlib import Path

from django.core.management.base import BaseCommand

from apps.ingest.models import DataVersion, PanelRecord


def build_audit_report() -> dict:
    version = DataVersion.objects.filter(kind="panel", status="active").first()
    if version is None:
        return {"error": "没有激活的面板数据版本"}
    records = PanelRecord.objects.filter(version=version)
    issues = []

    for rec in records.iterator():
        vals = {k: rec.__dict__.get(k) for k in ("population_resident", "gdp", "secondary", "primary", "tertiary")}
        missing = [k for k, v in vals.items() if v is None]
        if missing:
            issues.append({"record": str(rec), "type": "缺值", "fields": missing})
        if rec.gdp and (rec.primary is not None or rec.secondary is not None or rec.tertiary is not None):
            comp = sum(v or 0 for v in (rec.primary, rec.secondary, rec.tertiary))
            if comp and abs(comp - rec.gdp) / rec.gdp > 0.05:
                issues.append({"record": str(rec), "type": "构成和偏差", "gdp": rec.gdp, "comp": comp})

    return {
        "version": version.label,
        "records": records.count(),
        "missing_records": len([i for i in issues if i["type"] == "缺值"]),
        "composition_issues": len([i for i in issues if i["type"] == "构成和偏差"]),
        "issues": issues[:100],
    }


class Command(BaseCommand):
    help = "生成当前激活面板版本的数据审计报告（控制台 + 可选输出目录）"

    def add_arguments(self, parser):
        parser.add_argument("--output", type=str, default="", help="输出目录，写入 JSON 与 Markdown")

    def handle(self, *args, **options):
        report = build_audit_report()
        if "error" in report:
            self.stdout.write(self.style.WARNING(report["error"]))
            return
        lines = [
            "# 数据审计报告",
            "",
            f"- 版本: {report.get('version')}",
            f"- 记录数: {report.get('records')}",
            f"- 缺值记录: {report.get('missing_records')}",
            f"- 构成和偏差: {report.get('composition_issues')}",
        ]
        for i in report.get("issues", [])[:20]:
            lines.append(f"- {i['type']}: {i['record']} {i.get('gdp', '')} {i.get('comp', '')}")
        text = "\n".join(lines)
        self.stdout.write(text)
        if options["output"]:
            out = Path(options["output"])
            out.mkdir(parents=True, exist_ok=True)
            (out / "data-audit.md").write_text(text, encoding="utf-8")
            (out / "data-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
