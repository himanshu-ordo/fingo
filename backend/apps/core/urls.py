from django.urls import path

from apps.core import views

urlpatterns = [
    path("health/live", views.LivenessView.as_view(), name="health-live"),
    path("health/ready", views.ReadinessView.as_view(), name="health-ready"),
    path("system/status", views.SystemStatusView.as_view(), name="system-status"),
    path("system/heartbeats", views.HeartbeatCreateView.as_view(), name="heartbeat-create"),
    path(
        "system/heartbeats/<uuid:task_id>",
        views.HeartbeatDetailView.as_view(),
        name="heartbeat-detail",
    ),
]
