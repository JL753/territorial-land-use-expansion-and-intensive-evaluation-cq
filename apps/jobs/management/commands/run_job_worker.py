"""单机任务工作进程。

--once：认领并处理至多一条任务后退出（测试可经 call_command 注入无网络
handler）；常驻模式无任务时周期性等待，Ctrl+C 干净退出且保持数据库记录。
不在任何位置自动启动常驻 worker。
"""
import logging
import time

from django.core.management.base import BaseCommand, CommandError

from apps.jobs import worker

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "单机任务工作进程：--once 处理至多一条后退出，否则常驻轮询。"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="认领并处理至多一条任务后退出")
        parser.add_argument(
            "--idle-seconds", type=float, default=5.0,
            help="常驻模式无可用任务时的等待秒数（默认 5.0）",
        )

    def handle(self, *args, **options):
        idle_seconds = options["idle_seconds"]
        if idle_seconds < 1:
            raise CommandError(f"--idle-seconds 必须 >= 1，当前值: {idle_seconds!r}")
        if options["once"]:
            processed = worker.process_one()
            self.stdout.write("已处理一条任务。" if processed else "没有可认领的任务。")
            return
        self.stdout.write("任务 worker 已启动（Ctrl+C 退出）。")
        try:
            while True:
                processed = False
                try:
                    processed = worker.process_one()
                except Exception:
                    # 瞬时错误不杀死常驻循环：记日志、短暂退避后继续
                    logger.exception("处理任务时发生异常，稍后重试。")
                if not processed:
                    time.sleep(idle_seconds)
        except KeyboardInterrupt:
            self.stdout.write("任务 worker 已退出，数据库记录保持不变。")
