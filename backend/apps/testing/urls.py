from django.urls import path

from apps.testing import views

urlpatterns = [
    path("projects/<uuid:project_id>/tests", views.TestListView.as_view(), name="test-list")
]
