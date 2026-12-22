from uuid import uuid4
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from apps.analysis.models import AnalysisRun
from apps.analysis.runs import create_run
from apps.jobs.worker import run_job
from apps.library.models import CatalogHead
from apps.library.rasters import legend_digest
from .load_chongqing import ESA, ESA_NAME, IO, IO_NAME


class Command(BaseCommand):
    help = "使用当前已审核快照生成重庆研究运行及评价"

    def add_arguments(self, p):
        p.add_argument("--actor", required=True)
        p.add_argument("--edition", type=int, required=True)
        p.add_argument("--task", choices=["esa", "io", "annual", "all"], default="all")

    def handle(self, *args, **o):
        owner = get_user_model().objects.get(username=o["actor"], is_active=True)
        sid = CatalogHead.objects.get(pk=1).snapshot_id

        def run(kind, **params):
            from apps.analysis.parameters import validate_parameters

            clean = validate_parameters(kind, params)
            old = AnalysisRun.objects.filter(
                owner=owner, snapshot_id=sid, kind=kind, job__status="succeeded"
            )
            for candidate in old:
                if candidate.parameters == clean:
                    return candidate.pk
            r = create_run(
                owner, kind=kind, snapshot_id=sid, parameters=params, request_id=uuid4()
            )
            print("start", kind, r.pk, params, flush=True)
            run_job(r.job_id)
            r.refresh_from_db()
            if r.job.status != "succeeded":
                raise CommandError(str(r.job.error))
            print("published", r.pk, r.quality.get("coverage"), flush=True)
            return r.pk

        scope = dict(boundary_edition_id=o["edition"], region_codes=[])

        def scores(area, y):
            return [
                run(
                    "intensive",
                    **scope,
                    years=[y],
                    area_run_id=area,
                    weight_mode=m,
                    indicators=["population_resident", "secondary", "tertiary"]
                )
                for m in ["entropy", "equal"]
            ]

        if o["task"] in ["esa", "all"]:
            for year in [2020, 2021]:
                area = run(
                    "expansion",
                    **scope,
                    years=[year],
                    product=ESA_NAME,
                    stock_only=True,
                    legend_digest=legend_digest(ESA_NAME, ESA)
                )
                scores(area, year)
        if o["task"] in ["io", "all", "annual"]:
            ys = (
                list(range(2017, 2024))
                if o["task"] != "io"
                else [2017, 2020, 2022, 2023]
            )
            area = run(
                "expansion",
                **scope,
                years=ys,
                product=IO_NAME,
                minimum_coverage=0.95,
                legend_digest=legend_digest(IO_NAME, IO)
            )
            for year in [2020, 2022]:
                intensive = scores(area, year)[0]
                run(
                    "association",
                    year=year,
                    expansion_run_id=area,
                    intensive_run_id=intensive,
                )
