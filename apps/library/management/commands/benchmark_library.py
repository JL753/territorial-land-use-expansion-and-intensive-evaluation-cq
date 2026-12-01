"""D3 基准命令：两个一次性隔离库分别运行规则与规则+AI 识别，对照封存真值。

父进程只生成/校验夹具、创建运行目录并为每个臂派生子进程（子进程以
LAND_DB_PATH/LAND_LIBRARY_ROOT 指向运行目录内的一次性 SQLite 与资料目录，
绝不触碰当前开发库）；臂进程执行真实导入管线并写 benchmark.json，父进程
汇总 report.json。模拟 provider 显式标注 mock_provider，不当作真实模型结果；
真实本地模型只在 --ai-provider local 显式选择时运行（本次验收不运行）。
不向任何外部服务发送资料或诊断信息。
"""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.library.benchmark_fixtures import (
    MANIFEST_NAME,
    fixture_input_digest,
    load_benchmark_manifest,
    write_benchmark_fixtures,
)

# 臂名 → 该臂的 provider 设置（off=仅规则；mock/local 为规则+AI 路径）
ARMS = {"rule-only": "off", "rule+mock_provider": "mock"}
ARMS_LOCAL = {"rule-only": "off", "rule+local_model": "local"}
ARM_TIMEOUT_SECONDS = 900


def arm_environment(*, base_dir, run_dir, arm, ai):
    """子进程环境：存储路径全部指向运行目录内的一次性目录。"""
    env = dict(os.environ)
    env.update({
        "LAND_DB_PATH": str(run_dir / arm / "db.sqlite3"),
        "LAND_LIBRARY_ROOT": str(run_dir / arm / "library"),
        "LAND_AI_MAPPING": "0" if ai == "off" else "1",
        "LAND_BENCHMARK_RUN": str(run_dir),
        "LAND_BENCHMARK_ARM": arm,
        "LAND_BENCHMARK_AI": ai,
        "PYTHONUNBUFFERED": "1",
    })
    return env


def run_directory(output_root: Path, run_id=None) -> Path:
    """运行目录必须是新目录：既有运行绝不覆盖，保证记录可复算。"""
    output_root = Path(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    name = run_id or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = output_root / name
    try:
        run_dir.mkdir()
    except FileExistsError:
        raise ValueError(f"运行目录已存在，拒绝覆盖: {run_dir}") from None
    return run_dir


def _repo_commit(base_dir):
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=base_dir,
            capture_output=True, text=True, timeout=10,
        )
        return completed.stdout.strip() or "unavailable"
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def _fixtures_dir(path):
    fixtures = Path(path).resolve()
    if fixtures.is_dir() and not any(fixtures.iterdir()):
        write_benchmark_fixtures(fixtures)
    if not fixtures.is_dir() or not (fixtures / MANIFEST_NAME).is_file():
        raise CommandError(f"--fixtures 必须是已生成的基准夹具目录（或空目录自动生成）: {fixtures}")
    return fixtures


class Command(BaseCommand):
    help = ("D3 基准：对两个新隔离库分别运行规则与规则+AI 识别，对照封存真值并写报告。"
            "输出目录在 outputs/library-benchmark（已忽略），不修改当前可用库。")

    def add_arguments(self, parser):
        parser.add_argument("--fixtures", required=True, type=Path,
                            help="合成基准夹具目录（空目录将自动生成）")
        parser.add_argument("--output", required=True, type=Path,
                            help="报告根目录，如 outputs/library-benchmark")
        parser.add_argument("--run-id", default=None, help="运行编号（默认 UTC 时间戳）")
        parser.add_argument("--ai-provider", choices=["mock", "local"], default="mock",
                            help="规则+AI 臂的 provider：mock=确定性脚本（默认）；"
                                 "local=本机回环模型端点（显式选择才运行，本次验收不运行）")
        parser.add_argument("--run-arm", default=None,
                            help="内部参数：在子进程中执行单个臂")

    def handle(self, *args, **options):
        if options["run_arm"]:
            self._handle_arm(options)
        else:
            self._handle_parent(options)

    def _handle_parent(self, options):
        fixtures = _fixtures_dir(options["fixtures"])
        run_dir = run_directory(Path(options["output"]), options["run_id"])
        shutil.copy2(fixtures / MANIFEST_NAME, run_dir / MANIFEST_NAME)
        commit = _repo_commit(settings.BASE_DIR)
        arm_specs = dict(ARMS if options["ai_provider"] == "mock" else ARMS_LOCAL)
        input_digest = fixture_input_digest(fixtures)
        arms = {}
        for name, ai in arm_specs.items():
            env = arm_environment(base_dir=settings.BASE_DIR, run_dir=run_dir, arm=name, ai=ai)
            env["LAND_BENCHMARK_COMMIT"] = commit
            completed = subprocess.run(
                [sys.executable, str(settings.BASE_DIR / "manage.py"), "benchmark_library",
                 "--run-arm", name, "--fixtures", str(fixtures),
                 "--output", str(run_dir), "--ai-provider", options["ai_provider"]],
                cwd=settings.BASE_DIR, env=env, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=ARM_TIMEOUT_SECONDS,
            )
            if completed.returncode != 0:
                raise CommandError(
                    f"臂 {name} 失败（退出码 {completed.returncode}）:\n"
                    f"{completed.stdout}\n{completed.stderr}"
                )
            arms[name] = {"arm_json": f"{name}/benchmark.json",
                          "summary": self._arm_summary(run_dir / name / "benchmark.json")}
        report = {
            "run_id": run_dir.name,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "protocol": "docs/experiments/library-protocol.md",
            "fixtures": {"dir": str(fixtures), "manifest": MANIFEST_NAME,
                         "input_digest": input_digest},
            "identity_check": {
                "same_inputs": all(
                    arms[name]["summary"]["method"]["input_digest"] == input_digest
                    for name in arms
                ),
                "note": "两个臂使用同一夹具目录与封存真值；仅 LAND_AI_MAPPING 与 provider 不同",
            },
            "arms": arms,
            "scope_and_gaps": [
                "真实模型组未实测（本次验收只运行 mock_provider 与仅规则臂；"
                "--ai-provider local 为显式选择路径，未运行）",
                "通用模型与专业 GIS 对照组未实测（protocol §2 对照组，超出 D3 命令范围）",
                "人工计时未采集（自动化脚本运行无人工操作员；脚本耗时不计入人工时间）",
                "机器等待时间未采集（进程内 worker 同步处理，无排队等待）",
                "像元级扩张/集约计算属分析层（apps/analysis），D3 只验证资料库融合层；"
                "栅格手算真值已封存于夹具 manifest 供分析层对照",
                "本报告不构成对任何对照工具的时间优势或正确性结论",
            ],
            "notes": [
                "mock_provider 运行不当作真实模型结果；真实模型差异列为未实测",
                "样本为 4 个合成县的小样本；未观察到错误不等于证明错误率不增加",
                "未向任何外部服务发送实际资料、上传或诊断信息",
            ],
        }
        (run_dir / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
        )
        self.stdout.write(f"基准完成：{run_dir / 'report.json'}")

    def _handle_arm(self, options):
        run_dir = Path(os.environ.get("LAND_BENCHMARK_RUN", "")).resolve()
        arm = os.environ.get("LAND_BENCHMARK_ARM", "")
        ai = os.environ.get("LAND_BENCHMARK_AI", "off")
        commit = os.environ.get("LAND_BENCHMARK_COMMIT", "unavailable")
        if not run_dir.is_dir() or not arm:
            raise CommandError("缺少父进程设置的隔离运行环境变量。")
        from apps.library.benchmark_arm import run_benchmark_arm

        run_benchmark_arm(
            arm=arm, ai=ai, fixtures_dir=_fixtures_dir(options["fixtures"]),
            run_dir=run_dir, commit=commit,
        )
        self.stdout.write(f"[{arm}] 完成")

    def _arm_summary(self, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {
            "provider": data["provider"], "model_calls": data["model_calls"],
            "method": data["method"],
            "totals": data["totals"],
            "history": data["history"],
        }
