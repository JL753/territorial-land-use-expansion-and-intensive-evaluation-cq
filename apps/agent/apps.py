from django.apps import AppConfig

APPROVED_IMPORT_KIND = "agent.import_staged"


class AgentConfig(AppConfig):
    name = "apps.agent"

    def ready(self):
        from apps.jobs.handlers import registry

        registry.register("agent.reply", _reply, retryable=False)
        registry.register(APPROVED_IMPORT_KIND, _approved_import, retryable=False)


def _reply(job, payload):
    from .replies import run_reply

    return run_reply(job)


def _approved_import(job, payload):
    from .approved_import import run_approved_import

    return run_approved_import(job, payload)
