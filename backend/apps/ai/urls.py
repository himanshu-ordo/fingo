from django.urls import path

from apps.ai import views

urlpatterns = [
    path(
        "projects/<uuid:project_id>/generations",
        views.GenerationListView.as_view(),
        name="generation-list",
    )
]
