from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from workspaces.permissions import require_membership, require_writer

from . import services
from .models import Approval, Persona


class PersonaSerializer(serializers.ModelSerializer):
    name = serializers.CharField(max_length=24, trim_whitespace=True)

    class Meta:
        model = Persona
        fields = ["name", "personality", "language", "instructions", "voice", "time_zone"]

    def validate_name(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("Give your assistant a name.")
        return value

    def validate_time_zone(self, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise serializers.ValidationError("Unknown time zone.") from exc
        return value


class ApprovalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Approval
        fields = [
            "id",
            "tool",
            "risk",
            "summary",
            "arguments",
            "status",
            "result",
            "created_at",
            "decided_at",
        ]


@api_view(["GET", "PATCH"])
def persona(request: Request, workspace_id) -> Response:
    if request.method == "PATCH":
        membership = require_writer(request, workspace_id)
    else:
        membership = require_membership(request, workspace_id)
    obj = services.persona_for(membership.workspace, request.user)
    if request.method == "PATCH":
        serializer = PersonaSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
    return Response(PersonaSerializer(obj).data)


@api_view(["GET"])
def approval_list(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    items = Approval.objects.for_workspace(membership.workspace).filter(user=request.user)
    wanted = request.query_params.get("status")
    if wanted in Approval.Status.values:
        items = items.filter(status=wanted)
    return Response(ApprovalSerializer(items[:100], many=True).data)


def _decide(request: Request, workspace_id, approval_id, approve: bool) -> Response:
    membership = require_writer(request, workspace_id)
    try:
        approval = services.decide(
            approval_id=approval_id,
            workspace=membership.workspace,
            user=request.user,
            approve=approve,
            request=request,
        )
    except Approval.DoesNotExist as exc:
        raise NotFound() from exc
    return Response(ApprovalSerializer(approval).data, status=status.HTTP_200_OK)


@api_view(["POST"])
def approval_approve(request: Request, workspace_id, approval_id) -> Response:
    return _decide(request, workspace_id, approval_id, True)


@api_view(["POST"])
def approval_reject(request: Request, workspace_id, approval_id) -> Response:
    return _decide(request, workspace_id, approval_id, False)
