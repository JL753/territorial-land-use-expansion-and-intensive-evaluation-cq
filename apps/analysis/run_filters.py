"""Read-only filters for an owner's run list, evaluated before slicing the queryset."""
from django.db.models import BooleanField, F, Func, Value
from django.db.models.fields.json import KeyTransform

from apps.analysis.contracts import invalid, query_int, region_code, text
from apps.analysis.methods import CURRENT_METHODS
from apps.analysis.models import AnalysisRun
from apps.analysis.serializers import BOUNDARY, KIND_VALUES, PAGE, REGION, SNAPSHOT, YEAR, query
from apps.jobs.models import Job

_STATUSES = tuple(status for status, _ in Job.STATUS_CHOICES)
RUN_FILTERS = [
    query("kind", {"type": "string", "enum": list(KIND_VALUES)}, "Kind of owned analysis run."),
    query("status", {"type": "string", "enum": list(_STATUSES)}, "Recorded status of the run's job."),
    SNAPSHOT, BOUNDARY, YEAR, REGION,
    query("method_version", {"type": "string", "maxLength": 64}, "Exact registered method version."),
    PAGE,
]


class _JsonMember(Func):
    """SQLite JSON arrays: compare one scalar, never a substring of a county code."""
    arity = 2
    output_field = BooleanField()

    def as_sqlite(self, compiler, connection, **extra_context):
        array, array_params = compiler.compile(self.source_expressions[0])
        value, value_params = compiler.compile(self.source_expressions[1])
        sql = f"EXISTS (SELECT 1 FROM json_each({array}) AS member WHERE member.value = {value})"
        return sql, (*array_params, *value_params)


def owned_runs(owner, params):
    items = AnalysisRun.objects.filter(owner=owner).select_related("job")
    if (kind := params.get("kind")) is not None:
        if kind not in CURRENT_METHODS:
            raise invalid("kind", "未知分析模板。")
        items = items.filter(kind=kind)
    if (status := params.get("status")) is not None:
        if status not in _STATUSES:
            raise invalid("status", "未知运行状态。")
        items = items.filter(job__status=status)
    if (snapshot := query_int(params, "snapshot_id")) is not None:
        items = items.filter(snapshot_id=snapshot)
    if (boundary := query_int(params, "boundary_edition_id")) is not None:
        items = items.filter(fixed_inputs__boundary__id=boundary)
    if (year := query_int(params, "year", hi=9999)) is not None:
        items = items.filter(_JsonMember(F("available_years"), Value(year)), job__status="succeeded")
    if (code := params.get("region_code")) is not None:
        items = items.filter(_JsonMember(KeyTransform("region_codes", "fixed_inputs"), Value(region_code(code))))
    if (method := params.get("method_version")) is not None:
        items = items.filter(method_version=text(method, "method_version", 64))
    return items
