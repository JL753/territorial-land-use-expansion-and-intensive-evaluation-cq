"""Markdown report for the immutable result, not for the active catalog head."""
import re
from collections import Counter
from html import escape
from typing import Any

from apps.analysis.models import AnalysisRun
from apps.analysis.output import ComputedRun


def _markdown_text(text: str) -> str:
    return re.sub(r"([\\`*_[\]()])", r"\\\1", escape(text, quote=False))


def _definition_label(definition: dict[str, Any]) -> str:
    if definition["price_basis"] == "constant":
        return f"{definition['price_base_year']} 年不变价"
    if definition["price_basis"] == "nominal":
        return "当年名义价格（未作实际价格换算）"
    return "全县常住人口"


def _method_lines(run: AnalysisRun, output: ComputedRun) -> list[str]:
    quality = output.quality
    if run.kind == "expansion":
        raster, grid = quality["raster"], quality["grid"]
        return [f"- 分类栅格：{_markdown_text(raster['product'])}；类别 {raster['built_class']}；图例 `{raster['legend_digest']}`。",
                f"- 等积网格：{grid['crs']}，{grid['cell_metres']} m，最邻近重采样；最低覆盖率 {quality['minimum_coverage']:g}。"]
    if run.kind == "intensive":
        area, cohort = quality["area_source"], quality["cohort"]
        counts = output.charts["sensitivity"]["combinations"]
        lines = [f"- 单期完整覆盖面积来源：运行 #{area['run_id']}，方法 `{area['method_version']}`。",
                 f"- 共同样本：{len(cohort['counties'])} 县，{cohort['county_years']} 条县年；敏感性扫描 {counts} 组。"]
        for key, definition in quality["definitions"].items():
            lines.append(f"- `{key}`：{_definition_label(definition)}（{definition['original_unit']}），"
                         f"定义 `{quality['definition_digests'][key]}`。")
        lines.append("- 权重：" + "、".join(f"`{key}` {value:.12g}" for key, value in quality["weights"].items()))
        correlations = output.charts.get("indicator_correlations", [])
        threshold = output.charts.get("correlation_threshold", 0.8)
        high = sum(item["high_correlation"] for item in correlations)
        lines.append(f"- 指标冗余诊断：按年度县级横截面计算 Spearman ρ，共 {len(correlations)} 个指标组合；|ρ|≥{threshold:g} 的高相关组合 {high} 个。该诊断仅提示潜在冗余，不自动删除指标。")
        return lines
    return [f"- 固定上游：扩张运行 #{run.fixed_inputs['expansion']['run_id']}；集约运行 #{run.fixed_inputs['intensive']['run_id']}。",
            f"- 配对期间：{quality['period']['start_year']}—{quality['period']['year']}。"]


def render_report(run: AnalysisRun, output: ComputedRun, metrics: list[dict[str, Any]]) -> str:
    years = "、".join(map(str, output.years))
    quality = output.quality
    note_lines = [f"- {note}" for note in quality.get("notes", [])]
    metric_lines = [f"- {item['label']}（`{item['key']}`，{item['unit']}）：{item['valid']}/{item['count']} 条有值。" for item in metrics]
    lines = [f"# {run.title}", "", f"- 运行：{run.pk}", f"- 输入快照：{run.snapshot_id}",
             f"- 边界版本：{run.fixed_inputs['boundary']['id']}", f"- 县级范围：{len(run.fixed_inputs['region_codes'])} 县",
             f"- 年份：{years}", f"- 方法版本：`{run.method_version}`", f"- 依赖摘要：`{run.dependency_digest}`",
             "", "## 口径、覆盖与缺测", *_method_lines(run, output), *note_lines]
    exclusions = Counter(item.get("reason", item.get("exclusion")) for item in quality.get("exclusions", []))
    lines.append(f"- 排除记录：{sum(exclusions.values())} 条。")
    lines.extend(f"  - `{reason}`：{count} 条。" for reason, count in sorted(exclusions.items()))
    if "coverage" in quality:
        counts = quality["coverage"]
        lines.append(f"- 完整覆盖 {counts['complete']}、部分覆盖 {counts['partial']}、排除 {counts['excluded']}（县年或县期间）。")
    if "association" in output.charts:
        item = output.charts["association"]
        rho = item["rho"]
        rendered = f"{rho:.12g}" if rho is not None else f"无值（{item['reason']}）"
        lines.append(f"- Spearman ρ：{rendered}，有效匹配 {item['n']} 县；仅描述性，不证明因果。")
        thresholds = output.charts.get("quadrant_thresholds")
        quadrants = output.charts.get("quadrants", [])
        if thresholds:
            counts = Counter(row["quadrant"] for row in quadrants)
            labels = {"HH": "高扩张-高集约", "HL": "高扩张-低集约", "LH": "低扩张-高集约", "LL": "低扩张-低集约"}
            summary = "、".join(f"{labels[key]} {counts.get(key, 0)} 县" for key in ("HH", "HL", "LH", "LL"))
            lines.append(f"- 四象限：按匹配样本中位数阈值（扩张 {thresholds['x']:.12g}、集约 {thresholds['y']:.12g}）划分；{summary}。分类为相对分组，不代表因果或政策等级。")
    spatial = output.charts.get("spatial_autocorrelation")
    if spatial is not None:
        lines.extend(["", "## 空间自相关诊断"])
        if not spatial["available"]:
            lines.append("- 未计算：固定区县边界几何无效或不可用；未自动替换为空间权重矩阵。")
        else:
            lines.append(
                f"- 权重：Queen 邻接、行标准化；置换次数 {spatial['permutations']}；"
                f"随机种子 {spatial['seed']}；局部检验 BH-FDR 阈值 {spatial['alpha']:g}。"
            )
            variable_labels = {
                "expansion_intensity_pct": "年均扩张强度",
                "intensive_score": "集约利用得分",
            }
            for key, label in variable_labels.items():
                variable = spatial[key]
                global_result = variable["global_moran"]
                if global_result["i"] is None:
                    lines.append(f"- {label}：Global Moran's I 无法计算（{global_result['reason']}），有效邻接样本 {global_result['n']}。")
                else:
                    lines.append(
                        f"- {label}：Global Moran's I={global_result['i']:.6g}，"
                        f"期望值={global_result['expected_i']:.6g}，"
                        f"置换 p={global_result['p_value']:.6g}，n={global_result['n']}。"
                    )
                clusters = Counter(item["cluster"] for item in variable["local"])
                summary = "、".join(f"{name} {clusters.get(name, 0)} 县" for name in ("HH", "HL", "LH", "LL", "NS"))
                lines.append(f"  - 局部 LISA（FDR 校正后）：{summary}。")
                if variable["islands"]:
                    lines.append(f"  - 孤岛区县（无样本内邻居）：{'、'.join(variable['islands'])}。")
            lines.append("- 空间自相关用于描述空间集聚，不证明因果；局部显著性使用 Benjamini-Hochberg FDR 校正。")
    if group := quality.get("group_set"):
        source = group["source"]
        lines.extend(["", "## 分组来源", f"- {_markdown_text(group['name'])}（版本 {group['version']}），县级等权汇总。",
                      f"- {_markdown_text(source['title'])}：{_markdown_text(source['reference'])}。"])
        if asset := source.get("asset_sha256"):
            lines.append(f"- 成员表原件：`{asset}`。")
    lines.extend(["", "## 指标与有效记录", *metric_lines, "", "表格及空间结果以 evidence_key 查询方法和原件定位。", ""])
    return "\n".join(lines)
