from django.urls import path

from apps.analysis import configuration, read_views, result_views, run_views

urlpatterns = [
    path("regions", read_views.regions, name="analysis-regions"),
    path("observations", read_views.observations, name="analysis-observations"),
    path("indicators", read_views.indicators, name="analysis-indicators"),
    path("analysis/templates", configuration.template_list, name="analysis-templates"),
    path("analysis/availability", configuration.availability, name="analysis-availability"),
    path("analysis/schemes", configuration.schemes, name="analysis-schemes"),
    path("analysis/group-sets", configuration.group_sets, name="analysis-group-sets"),
    path("analysis/runs", run_views.run_collection, name="analysis-runs"),
    path("analysis/runs/<int:run_id>", run_views.run_detail, name="analysis-run"),
    path("analysis/runs/<int:run_id>/rerun", run_views.rerun_view, name="analysis-rerun"),
    path("analysis/runs/<int:run_id>/rows", result_views.rows, name="analysis-rows"),
    path("analysis/runs/<int:run_id>/map", result_views.map_results, name="analysis-map"),
    path("analysis/runs/<int:run_id>/charts", result_views.charts, name="analysis-charts"),
    path("analysis/runs/<int:run_id>/evidence", result_views.evidence, name="analysis-evidence"),
    path("analysis/runs/<int:run_id>/export/<str:export_format>", result_views.export, name="analysis-export"),
]
