"""Small shared validation and fingerprinting primitives."""
import json
import re
from functools import wraps
from hashlib import sha256

from apps.api.errors import json_error

CODE = re.compile(r"[0-9]{6}\Z")
HEX_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
PAGE_SIZE = 20
RESULT_PAGE_SIZE = 100
MAX_PK = (1 << 63) - 1


class AnalysisProblem(Exception):
    def __init__(self, code, message, *, status=400, fields=None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.fields = fields or {}


def handle_problem(view):
    @wraps(view)
    def guarded(*args, **kwargs):
        try:
            response = view(*args, **kwargs)
        except AnalysisProblem as exc:
            return json_error(exc.code, str(exc), status=exc.status, fields=exc.fields)
        response["Cache-Control"] = "private, no-store"
        return response
    return guarded


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def digest(value):
    return sha256(canonical_json(value)).hexdigest()


def invalid(field, message):
    return AnalysisProblem("invalid_parameters", message, fields={"parameter": field})


def object_fields(value, field, *, required=(), optional=()):
    if not isinstance(value, dict):
        raise invalid(field, f"{field} 必须是对象。")
    missing = set(required) - value.keys()
    unexpected = value.keys() - (set(required) | set(optional))
    if missing or unexpected:
        raise AnalysisProblem("invalid_parameters", f"{field} 有缺失或不支持的字段。", fields={
            "parameter": field, "missing": sorted(missing), "unexpected": sorted(unexpected),
        })
    return value


def integer(value, field, *, lo=1, hi=MAX_PK):
    if type(value) is not int or not lo <= value <= hi:
        raise invalid(field, f"{field} 必须为 {lo} 至 {hi} 的整数。")
    return value


def text(value, field, size=96):
    if not isinstance(value, str) or not value.strip() or len(value) > size or any(ord(ch) < 32 for ch in value):
        raise invalid(field, f"{field} 必须为非空文本（最多 {size} 字符）。")
    return value.strip()


def region_code(value, field="region_code"):
    if not isinstance(value, str) or CODE.fullmatch(value) is None:
        raise invalid(field, f"{field} 必须为六位行政区代码。")
    return value


def county_codes(value, field="region_codes"):
    if not isinstance(value, list) or len(value) > 10000:
        raise invalid(field, f"{field} 必须为县级代码列表。")
    codes = [region_code(item, field) for item in value]
    if len(codes) != len(set(codes)):
        raise invalid(field, f"{field} 不得包含重复县。")
    return sorted(codes)


def hex_digest(value, field):
    if not isinstance(value, str) or not HEX_DIGEST.fullmatch(value):
        raise invalid(field, f"{field} 必须为 SHA-256 摘要。")
    return value


def query_int(query, field, *, default=None, hi=MAX_PK):
    value = query.get(field)
    if value is None:
        return default
    try:
        if not value.isascii() or not value.isdecimal():
            raise ValueError
        number = int(value)
        if not 1 <= number <= hi:
            raise ValueError
        return number
    except ValueError:
        raise AnalysisProblem("invalid_query", f"{field} 必须为正整数。", fields={"parameter": field}) from None


def page_slice(page, size=PAGE_SIZE):
    offset = (page - 1) * size
    return slice(offset, offset + size)


def next_page(page, count, size=PAGE_SIZE):
    return page + 1 if page * size < count else None
