"""Download bundle assembled exclusively from the run's registered private exports."""
from tempfile import SpooledTemporaryFile
from zipfile import ZipFile

from apps.analysis.contracts import AnalysisProblem
from apps.analysis.results import artifact_path


BUNDLE_MEMBERS = {"csv": "metrics.csv", "geojson": "metrics.geojson", "report": "report.md"}


def bundle_exports(run):
    # A bundle represents a published report, not an implicit rerun or archived originals.
    report = artifact_path(run, "report")
    bundle = SpooledTemporaryFile(max_size=8 * 1024**2, mode="w+b")
    try:
        with ZipFile(bundle, "w") as archive:
            for key, name in BUNDLE_MEMBERS.items():
                if key in run.artifact_refs:
                    archive.write(report if key == "report" else artifact_path(run, key), name)
        bundle.seek(0)
        return bundle
    except OSError as exc:
        bundle.close()
        raise AnalysisProblem("artifact_unavailable", "无法打包该运行已登记的成果。", status=409) from exc
    except BaseException:
        bundle.close()
        raise
