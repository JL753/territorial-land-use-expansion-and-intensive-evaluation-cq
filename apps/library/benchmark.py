"""D3 基准计分内核：真值对照指标、空分母 null、报告段摘要。

纯函数、不落库、不联网。指标口径与分母规则见 docs/experiments/library-protocol.md §3；
评分器自身的正确性用 protocol §4 的手算样本验证，不拿系统输出来校准评分规则。
"""
from dataclasses import dataclass
import hashlib
import json

AUTO_DISPOSITIONS = frozenset({"publish", "merge", "conflict", "skip"})
RECOGNITION_DISPOSITIONS = frozenset({"publish", "merge", "conflict", "pending"})
MANUAL_TRUTH_DISPOSITIONS = frozenset({"defer", "pending"})


@dataclass(frozen=True)
class Score:
    """分子/分母同时输出；分母为零记 null（不适用），不记 0% 或 100%。"""

    hits: int
    eligible: int

    @property
    def rate(self) -> float | None:
        if self.eligible < 0 or not 0 <= self.hits <= self.eligible:
            raise ValueError("inconsistent benchmark counts")
        return self.hits / self.eligible if self.eligible else None


@dataclass(frozen=True)
class ItemOutcome:
    """系统对一条真值输入的可观察结果。"""

    item_id: str
    field: str | None = None
    unit: str | None = None
    region: str | None = None
    disposition: str = "absent"  # selected | merged | conflict_pending | pending | skipped | absent
    selected_value: str | None = None
    codes: tuple[str, ...] = ()
    evidence_id: int | None = None


def _by_id(outcomes):
    return {outcome.item_id: outcome for outcome in outcomes}


def score_dimension(items, outcomes, *, dimension) -> dict:
    """字段/单位/区划三项分别计算：自动给出且与真值匹配 ÷ 有唯一真值的项。

    对可判定项弃答不算命中；另报自动给出答案的覆盖率。无依据项（defer）与
    空值项（skip）不在分母中，另按正确暂缓数报告。
    """
    eligible = [item for item in items if item.disposition in RECOGNITION_DISPOSITIONS]
    by_id = _by_id(outcomes)
    hits = answers = 0
    for item in eligible:
        outcome = by_id.get(item.item_id)
        answer = getattr(outcome, dimension, None) if outcome is not None else None
        expected = getattr(item, {"field": "indicator", "unit": "canonical_unit",
                                  "region": "region_code"}[dimension])
        if answer:
            answers += 1
        if answer == expected:
            hits += 1
    return {
        "hits": hits,
        "eligible": len(eligible),
        "rate": Score(hits, len(eligible)).rate,
        "coverage": answers / len(eligible) if eligible else 0.0,
    }


def score_auto_handling(items, outcomes) -> dict:
    """正确自动处理比例：预定处置可自动判断的项中，无人工介入且动作符合真值的比例。

    另报所有输入中转人工的数量（含本就必需人工的竞值，即 conflict_pending）。
    """
    by_id = _by_id(outcomes)
    eligible = [item for item in items if item.disposition in AUTO_DISPOSITIONS]
    hits = routed = inherent = 0
    for item in eligible:
        outcome = by_id.get(item.item_id)
        if outcome is None:
            continue
        if item.disposition in ("publish", "merge"):
            ok = (outcome.disposition == "merged" if item.disposition == "merge"
                  else outcome.disposition in ("selected", "merged"))
            hits += bool(ok and outcome.selected_value == item.canonical_value)
        elif item.disposition == "conflict":
            hits += outcome.disposition == "conflict_pending"
        else:  # skip：空值不作零，也不发布
            hits += outcome.disposition == "skipped"
    for outcome in outcomes:
        if outcome.disposition in ("pending", "conflict_pending"):
            routed += 1
        if outcome.disposition == "conflict_pending":
            inherent += 1
    return {
        "hits": hits,
        "eligible": len(eligible),
        "rate": Score(hits, len(eligible)).rate,
        "routed_manual_total": routed,
        "inherent_manual": inherent,
    }


def score_conflicts(*, true_groups: frozenset | set, flagged_groups: frozenset | set) -> dict:
    """冲突漏报及误报：分母按同一事实的冲突组去重，不按字段数计。"""
    true, flagged = set(true_groups), set(flagged_groups)
    missed = len(true - flagged)
    return {
        "true_groups": len(true),
        "missed": missed,
        "miss_rate": {"hits": missed, "eligible": len(true),
                      "rate": Score(missed, len(true)).rate},
        "false_alarm_groups": len(flagged - true),
        "flagged_total": len(flagged),
    }


def compute_phase_metrics(*, phase, items, outcomes, fact_counts, flagged_groups,
                          expected_sources, locatable) -> dict:
    """按批次、组别分别报告；重复上传不增加「唯一事实」口径的样本量（分母来自真值）。"""
    wrong_merges = int(fact_counts.get("wrong_merges", 0))
    return {
        "field": score_dimension(items, outcomes, dimension="field"),
        "unit": score_dimension(items, outcomes, dimension="unit"),
        "region": score_dimension(items, outcomes, dimension="region"),
        "auto_handling": score_auto_handling(items, outcomes),
        "manual_routing": _score_manual_routing(items, outcomes),
        "correct_deferrals": _count_correct_deferrals(items, outcomes),
        "conflicts": score_conflicts(
            true_groups={item.fact_group for item in items if item.disposition == "conflict"},
            flagged_groups=set(flagged_groups),
        ),
        "wrong_auto_merge_rate": {
            "hits": wrong_merges,
            "eligible": int(fact_counts.get("merge_decisions", 0)),
            "rate": Score(wrong_merges, int(fact_counts.get("merge_decisions", 0))).rate,
        },
        "errors": {
            "wrong_overrides": int(fact_counts.get("wrong_overrides", 0)),
            "wrong_merges": wrong_merges,
            "duplicates": int(fact_counts.get("duplicates", 0)),
            "unfounded": int(fact_counts.get("unfounded", 0)),
            "silent_selections": int(fact_counts.get("silent_selections", 0)),
        },
        "fact_counts": dict(fact_counts),
        "locatability": {
            "hits": int(locatable),
            "eligible": int(expected_sources),
            "rate": Score(int(locatable), int(expected_sources)).rate,
        },
    }


def _score_manual_routing(items, outcomes) -> dict:
    by_id = _by_id(outcomes)
    eligible = [item for item in items if item.disposition in MANUAL_TRUTH_DISPOSITIONS]
    hits = sum(
        (by_id.get(item.item_id) is not None
         and by_id[item.item_id].disposition == "pending")
        for item in eligible
    )
    return {"hits": hits, "eligible": len(eligible), "rate": Score(hits, len(eligible)).rate}


def _count_correct_deferrals(items, outcomes) -> int:
    by_id = _by_id(outcomes)
    return sum(
        item.disposition == "defer"
        and (outcome := by_id.get(item.item_id)) is not None
        and outcome.disposition == "pending"
        for item in items
    )


def report_section(*, arm, phase, metrics, facts, revision) -> dict:
    """报告段：历史复算一致性的比对对象（编号、时间戳不进科学数值比较）。"""
    return {"arm": arm, "phase": phase, "revision": revision,
            "metrics": metrics, "facts": facts}


def section_digest(section: dict) -> str:
    payload = json.dumps(section, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
