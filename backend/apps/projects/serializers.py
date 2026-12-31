from typing import Any

from rest_framework import serializers

from apps.projects import paths
from apps.projects.models import Project, ProjectFile, Snapshot


class ProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ["id", "name", "goal", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {
            "name": {"error_messages": {"blank": "Give the project a name."}},
            "goal": {"error_messages": {"blank": "Describe what you want to build."}},
        }


class PathField(serializers.CharField):
    default_error_messages = {"blank": "Give the file a name."}

    def to_internal_value(self, data: Any) -> str:
        try:
            return paths.check_path(super().to_internal_value(data))
        except paths.InvalidPath as exc:
            raise serializers.ValidationError(str(exc)) from exc


class NewFileSerializer(serializers.Serializer):
    path = PathField()
    content = serializers.CharField(allow_blank=True, trim_whitespace=False, default="")


class UploadSerializer(serializers.Serializer):
    path = PathField()
    file = serializers.FileField(
        error_messages={"required": "Choose a file.", "empty": "This file is empty."}
    )


class FileChangeSerializer(serializers.Serializer):
    version = serializers.IntegerField(
        min_value=1, help_text="The version that was read before making this change."
    )
    path = PathField(required=False)
    content = serializers.CharField(allow_blank=True, trim_whitespace=False, required=False)


class FileSerializer(serializers.ModelSerializer):
    """What a list shows: everything except the content."""

    kind = serializers.SerializerMethodField()

    class Meta:
        model = ProjectFile
        fields = ["id", "path", "kind", "content_type", "size", "version", "updated_at"]
        read_only_fields = fields

    def get_kind(self, file: ProjectFile) -> str:
        return "asset" if file.is_asset else "text"


class SnapshotSerializer(serializers.ModelSerializer):
    """Needs `file_count` on the snapshot, and the digest of the working copy as `current`."""

    files = serializers.IntegerField(source="file_count")
    current = serializers.SerializerMethodField()

    class Meta:
        model = Snapshot
        fields = ["id", "number", "kind", "note", "files", "current", "created_at"]
        read_only_fields = fields

    def get_current(self, snapshot: Snapshot) -> bool:
        return snapshot.digest == self.context["current"]
