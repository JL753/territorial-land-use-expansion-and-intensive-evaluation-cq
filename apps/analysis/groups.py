"""Versioned sourced memberships and stable province/four-region definitions."""
from apps.analysis.catalog_inputs import county_scope, edition_in_snapshot, snapshot_by_id
from apps.analysis.contracts import AnalysisProblem, county_codes, hex_digest, integer, invalid, object_fields, text
from apps.analysis.models import GroupSet
from apps.library.models import Asset

PROVINCE_NAMES = dict(zip((
    "11", "12", "13", "14", "15", "21", "22", "23", "31", "32", "33", "34", "35", "36", "37",
    "41", "42", "43", "44", "45", "46", "50", "51", "52", "53", "54", "61", "62", "63", "64", "65", "71", "81", "82",
), (
    "北京市", "天津市", "河北省", "山西省", "内蒙古自治区", "辽宁省", "吉林省", "黑龙江省", "上海市",
    "江苏省", "浙江省", "安徽省", "福建省", "江西省", "山东省", "河南省", "湖北省", "湖南省", "广东省",
    "广西壮族自治区", "海南省", "重庆市", "四川省", "贵州省", "云南省", "西藏自治区", "陕西省", "甘肃省",
    "青海省", "宁夏回族自治区", "新疆维吾尔自治区", "台湾省", "香港特别行政区", "澳门特别行政区",
), strict=True))
FOUR_REGIONS = {
    "东部": "11 12 13 31 32 33 35 37 44 46".split(),
    "中部": "14 34 36 41 42 43".split(),
    "西部": "15 45 50 51 52 53 54 61 62 63 64 65".split(),
    "东北": "21 22 23".split(),
}
BUILTINS = ("province", "four_regions")


def provinces_for(edition):
    prefixes = sorted({code[:2] for code in edition.features.filter(level="county").values_list("code", flat=True)})
    known = dict(edition.features.filter(level="province").values_list("code", "name"))
    return [{"region_code": prefix + "0000", "name": known.get(prefix + "0000", PROVINCE_NAMES.get(prefix, prefix + "0000")),
             "has_geometry": prefix + "0000" in known} for prefix in prefixes]


def builtin_group(group_id, edition, codes):
    if group_id == "province":
        mapping = {prefix: name for prefix, name in PROVINCE_NAMES.items()}
        for code, name in edition.features.filter(level="province").values_list("code", "name"):
            mapping[code[:2]] = name
        groups = {}
        for code in codes:
            groups.setdefault(mapping.get(code[:2], code[:2] + "0000"), []).append(code)
        name = "省级分组"
        source = {"title": "行政区划代码 GB/T 2260", "reference": "按所选边界版本的县级代码省级前缀分组；不生成省级几何。"}
    else:
        groups = {name: [code for code in codes if code[:2] in prefixes] for name, prefixes in FOUR_REGIONS.items()}
        name = "东中西东北四大板块"
        source = {"title": "国家统计局《东西中部和东北地区划分方法》",
                  "reference": "国家统计局统计标准，2011 年 6 月 13 日；按原表的 31 个省级单位匹配所选县。"}
    return {"id": group_id, "name": name, "version": 1, "source": source, "groups": groups,
            "boundary_edition_id": edition.pk, "builtin": True}


def group_item(row, codes=None):
    groups = row.groups if codes is None else {
        name: [code for code in members if code in codes] for name, members in row.groups.items()
    }
    return {"id": row.pk, "name": row.name, "version": row.version, "source": row.source, "groups": groups,
            "snapshot_id": row.snapshot_id, "boundary_edition_id": row.boundary_edition_id, "builtin": False}


def pin_group(group_id, edition, codes):
    if group_id is None:
        return None
    if group_id in BUILTINS:
        return builtin_group(group_id, edition, codes)
    group = GroupSet.objects.filter(pk=group_id, boundary_edition_id=edition.pk).first()
    if group is None:
        raise AnalysisProblem("group_unavailable", "分组集不存在或属于其他区划版本。")
    item = group_item(group, set(codes))
    if not any(item["groups"].values()):
        raise AnalysisProblem("group_unavailable", "所选分组集与分析范围无共有成员。")
    return item


def validate_group(body):
    object_fields(body, "group_set", required=("name", "snapshot_id", "boundary_edition_id", "source", "groups"))
    source = object_fields(body["source"], "source", required=("title", "reference"), optional=("asset_sha256",))
    normalized = {"title": text(source["title"], "source.title", 128),
                  "reference": text(source["reference"], "source.reference", 512)}
    if "asset_sha256" in source:
        asset = hex_digest(source["asset_sha256"], "source.asset_sha256")
        if not Asset.objects.filter(pk=asset).exists():
            raise invalid("source.asset_sha256", "归档分组成员表不存在。")
        normalized["asset_sha256"] = asset
    snapshot = snapshot_by_id(integer(body["snapshot_id"], "snapshot_id"))
    edition = edition_in_snapshot(snapshot, integer(body["boundary_edition_id"], "boundary_edition_id"))
    groups = body["groups"]
    if not isinstance(groups, dict) or not 1 <= len(groups) <= 200:
        raise invalid("groups", "须提供 1 到 200 个具名成员组。")
    allowed, members = set(county_scope(edition, [])), {}
    for group, raw_codes in groups.items():
        group = text(group, "groups.name")
        codes = county_codes(raw_codes, "groups.members")
        if not codes or set(codes) - allowed or group in members:
            raise invalid("groups.members", "每组须有已选区划内的县，且组名不能重复。")
        members[group] = codes
    return {"name": text(body["name"], "name"), "snapshot": snapshot, "boundary_edition": edition,
            "source": normalized, "groups": members}
