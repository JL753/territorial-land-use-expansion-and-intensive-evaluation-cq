from django.urls import path

from apps.jobs import views

urlpatterns = [
    path("<uuid:job_id>", views.job_detail, name="job-detail"),
    path("<uuid:job_id>/retry", views.retry_job, name="job-retry"),
]
