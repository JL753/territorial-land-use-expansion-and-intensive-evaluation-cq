from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.api.errors import json_error
from apps.api.schema import ErrorEnvelopeSerializer
from apps.jobs import worker
from apps.jobs.models import Job
from apps.jobs.serializers import JobProgressSerializer, JobRetryTicketSerializer

CSRF_PARAMETER = OpenApiParameter("X-CSRFToken", OpenApiTypes.STR, OpenApiParameter.HEADER, required=True,
                                  description="由 /auth/session 返回并在每次登录后轮换的 CSRF 令牌。")
JOB_ERRORS = {401: ErrorEnvelopeSerializer, 403: ErrorEnvelopeSerializer, 404: ErrorEnvelopeSerializer,
              409: ErrorEnvelopeSerializer}


class JobProblem(Exception):
    """任务 API 的校验/冲突失败，映射为 {code,message,fields} 包络响应。"""

    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def job_for_owner(job_id, owner) -> Job:
    job = Job.objects.filter(pk=job_id).first()
    if job is None:
        raise JobProblem("job_not_found", "任务不存在。", 404)
    if job.owner_id != owner.pk:
        raise JobProblem("forbidden", "无权访问该任务。", 403)
    return job


@extend_schema(responses={200: JobProgressSerializer, **JOB_ERRORS})
@api_view(["GET"])
def job_detail(request, job_id):
    try:
        job = job_for_owner(job_id, request.user)
    except JobProblem as exc:
        return json_error(exc.code, exc.message, status=exc.status)
    return Response(JobProgressSerializer(job).data, headers={"Cache-Control": "no-store"})


@extend_schema(request=None, parameters=[CSRF_PARAMETER], responses={202: JobRetryTicketSerializer, **JOB_ERRORS})
@api_view(["POST"])
def retry_job(request, job_id):
    try:
        job = job_for_owner(job_id, request.user)
    except JobProblem as exc:
        return json_error(exc.code, exc.message, status=exc.status)
    if job.status != "failed":
        return json_error(
            "job_not_retryable", "仅失败的任务可以重试。", status=409,
            fields={"job_id": str(job.pk), "status": job.status},
        )
    if not worker.retryable(job):
        return json_error(
            "job_kind_not_retryable", "该任务不能按原输入重试，请核对参数或目录后重新提交。", status=409,
            fields={"kind": job.kind},
        )
    if not worker.retry(job):
        # 并发重试抢占了这次 CAS，任务状态已变，不能再回 202
        return json_error(
            "job_retry_conflict", "任务状态已变化，重试未生效。", status=409,
            fields={"job_id": str(job.pk)},
        )
    return Response({"job_id": job.pk}, status=202)
