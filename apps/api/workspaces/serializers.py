from rest_framework import serializers

from .models import Membership, Workspace


class WorkspaceSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = ["id", "name", "is_personal", "role", "created_at"]
        read_only_fields = ["id", "is_personal", "role", "created_at"]

    def get_role(self, obj: Workspace) -> str | None:
        return self.context.get("roles", {}).get(obj.pk)


class MemberSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email")
    name = serializers.CharField(source="user.first_name")

    class Meta:
        model = Membership
        fields = ["id", "email", "name", "role", "created_at"]
