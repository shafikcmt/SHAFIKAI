from rest_framework import serializers

from .models import Membership, Workspace


class WorkspaceSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = ["id", "name", "is_personal", "role", "created_at"]

    def get_role(self, obj) -> str | None:
        user = self.context["request"].user
        m = next((m for m in obj.memberships.all() if m.user_id == user.id), None)
        return m.role if m else None


class MemberSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email")

    class Meta:
        model = Membership
        fields = ["id", "email", "role", "created_at"]
