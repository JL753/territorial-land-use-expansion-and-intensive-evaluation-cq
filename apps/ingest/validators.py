"""行级校验。"""
import re
from datetime import date


def validate_code(value) -> str:
    c = str(value).strip()
    if not re.fullmatch(r"\d{6}", c):
        raise ValueError(f"行政区划代码必须是 6 位数字，收到: {value!r}")
    return c


def validate_year(value) -> int:
    try:
        y = int(str(value).strip())
    except ValueError:
        raise ValueError(f"年份必须是整数，收到: {value!r}")
    if not 1980 <= y <= date.today().year + 1:
        raise ValueError(f"年份超出合理范围 1980—{date.today().year + 1}: {y}")
    return y
