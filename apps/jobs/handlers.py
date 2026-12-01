"""kind → handler 注册表。

后续任务只需注册 library.import、analysis.expansion/intensive/association、
agent.reply 等 handler，不必改动 worker 核心。

Handler 契约
------------
handler 签名为 callable(job, payload)，job 为 apps.jobs.models.Job 实例：
(a) 工作只依赖 job.payload 与外部不可变输入（如资料库归档），不读其他可变状态；
(b) window_key 必须是 job.payload 的纯函数，保证每个窗口确定且可幂等重放；
(c) 每个窗口的副作用全部完成后，才写该窗口的检查点；
(d) 窗口之间调用 worker.renew_lease(job) 续租，失败必须抛 JobFailure 停止；
(e) 结束时返回 JSON 可序列化的结果；受控失败抛 JobFailure(code, message)。

检查点按窗口首次写入生效（first-write-wins），重复写入不再累加；只有窗口
结果完全由 payload 决定时，跳过已登记窗口才安全，因此 (b) 的确定性是硬要求。
"""
import functools


class HandlerRegistry:
    """kind → callable(job, payload) 的注册表；重试资格由注册方声明。"""

    def __init__(self):
        self._handlers: dict = {}
        self._retryable: set = set()

    def register(self, kind, handler=None, *, retryable=True):
        if handler is None:
            return functools.partial(self.register, kind, retryable=retryable)
        self._handlers[kind] = handler
        if retryable:
            self._retryable.add(kind)
        return handler

    def unregister(self, kind):
        self._handlers.pop(kind, None)
        self._retryable.discard(kind)

    def get(self, kind):
        return self._handlers.get(kind)

    def is_retryable(self, kind) -> bool:
        return kind in self._retryable


registry = HandlerRegistry()
