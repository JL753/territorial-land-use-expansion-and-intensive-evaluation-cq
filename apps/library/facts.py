"""确定性的面板数值归并内核：Decimal 比较，无浮点存储。

事实身份（区域、边界版本、年份、指标、口径）是否相同由上游 key_digest 决定，
本模块只比较规范数值本身；来源合并、观察不重复计权。
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Iterable, Literal


@dataclass(frozen=True)
class MergeDecision:
    action: Literal["missing", "append", "same", "conflict"]
    selected: str | None


def canonical_number(text: str) -> str:
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("invalid decimal input") from exc
    if not value.is_finite():
        raise ValueError("unsupported numeric precision")
    if value == 0:
        return "0"
    # 先基于 as_tuple 校验边界（O(系数位数)），避免 format(value, "f")
    # 把 1E99999999 之类的巨指数展开成超大字符串。
    # 去掉系数尾零后：有效位数 = len(stripped)；有效指数 e' = exponent + 去掉的位数；
    # 整数位数量 = 有效位数 + max(0, e')，非尾零小数位 = max(0, -e')。
    # 无害的尾零（如 120000.000000000000）不因十进制表示而误报。
    _, digits, exponent = value.as_tuple()
    stripped = "".join(map(str, digits)).rstrip("0")
    effective_exponent = exponent + (len(digits) - len(stripped))
    significant = len(stripped)
    if significant > 30 or significant + max(0, effective_exponent) > 30:
        raise ValueError("value out of range")
    if max(0, -effective_exponent) > 10:
        raise ValueError("unsupported numeric precision")
    canonical = format(value, "f")
    return canonical.rstrip("0").rstrip(".") if "." in canonical else canonical


def merge_values(current: str | None, incoming: Iterable[str]) -> MergeDecision:
    prior = canonical_number(current) if current is not None else None
    values = {canonical_number(item) for item in incoming}
    if not values:
        return MergeDecision("missing", prior)
    if len(values) > 1 or (prior is not None and values != {prior}):
        return MergeDecision("conflict", prior)
    if prior is not None:
        return MergeDecision("same", prior)
    return MergeDecision("append", values.pop())
