"""A common result envelope used by the three versioned computations."""
from dataclasses import dataclass, field
from typing import Any, TypedDict


class ResultRow(TypedDict):
    region_code: str
    year: int
    start_year: int | None
    metric: str
    value: float | None
    unit: str
    evidence_key: str


@dataclass
class ComputedRun:
    years: list[int]
    rows: list[ResultRow] = field(default_factory=list)
    charts: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)
    quality: dict[str, Any] = field(default_factory=dict)

    def add_rows(self, fields: dict[str, tuple[float | None, str]], *, region_code: str, year: int,
                 evidence_key: str, start_year: int | None = None) -> None:
        for metric, (value, unit) in fields.items():
            self.rows.append({"region_code": region_code, "year": year, "start_year": start_year,
                              "metric": metric, "value": value, "unit": unit, "evidence_key": evidence_key})
