from django.db.models import QuerySet
from rest_framework import status
from rest_framework.generics import get_object_or_404
from rest_framework.pagination import BasePagination
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from apps.core.api import success
from apps.core.throttling import UserThrottle
from apps.projects.models import Project
from apps.projects.serializers import ProjectSerializer


def projects_of(request: Request) -> QuerySet[Project]:
    """The only way views reach projects, so nobody can touch someone else's.

    Another person's project looks the same as one that does not exist.
    """
    return Project.objects.filter(owner=request.user)


class ProjectCreateThrottle(UserThrottle):
    scope = "project_create"


class ProjectListView(APIView):
    def get_throttles(self) -> list[UserThrottle]:
        return [ProjectCreateThrottle()] if self.request.method == "POST" else []

    def get(self, request: Request) -> Response:
        paginator: BasePagination = api_settings.DEFAULT_PAGINATION_CLASS()
        page = paginator.paginate_queryset(projects_of(request), request, view=self)
        return paginator.get_paginated_response(ProjectSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = ProjectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(owner=request.user)
        return success(serializer.data, status.HTTP_201_CREATED)


class ProjectDetailView(APIView):
    def get(self, request: Request, project_id: str) -> Response:
        project = get_object_or_404(projects_of(request), pk=project_id)
        return success(ProjectSerializer(project).data)

    def delete(self, request: Request, project_id: str) -> Response:
        get_object_or_404(projects_of(request), pk=project_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
