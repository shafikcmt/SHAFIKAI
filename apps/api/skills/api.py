from zoneinfo import available_timezones

from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from agents.tools import TOOLS
from audit.services import record
from memory.embeddings import embed
from usage.services import PlanLimitReached
from workspaces.permissions import require_membership, require_writer

from . import services
from .models import SampleReply, Skill, SkillTemplate

MAX_TRIGGERS = 10


def _clean_triggers(value: list) -> list[str]:
    if len(value) > MAX_TRIGGERS:
        raise serializers.ValidationError(f"Use at most {MAX_TRIGGERS} trigger phrases.")
    cleaned: list[str] = []
    for item in value:
        phrase = " ".join(str(item).split())
        if len(phrase) < 3:
            raise serializers.ValidationError("Each trigger phrase needs at least 3 characters.")
        if len(phrase) > 80:
            raise serializers.ValidationError("Trigger phrases can be at most 80 characters.")
        if phrase.casefold() not in {c.casefold() for c in cleaned}:
            cleaned.append(phrase)
    return cleaned


def _clean_tools(value: list) -> list[str]:
    unknown = [t for t in value if t not in TOOLS]
    if unknown:
        raise serializers.ValidationError(f"Unknown tools: {', '.join(map(str, unknown))}.")
    return list(dict.fromkeys(value))


class SkillSerializer(serializers.ModelSerializer):
    name = serializers.CharField(max_length=60, trim_whitespace=True)
    triggers = serializers.ListField(child=serializers.CharField(), required=False)
    allowed_tools = serializers.ListField(child=serializers.CharField(), required=False)
    schedule_hour = serializers.IntegerField(
        min_value=0, max_value=23, required=False, allow_null=True
    )

    class Meta:
        model = Skill
        fields = [
            "id",
            "name",
            "description",
            "triggers",
            "steps",
            "allowed_tools",
            "enabled",
            "schedule_hour",
            "timezone",
            "last_run_on",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "last_run_on", "created_at", "updated_at"]

    def validate_triggers(self, value: list) -> list[str]:
        return _clean_triggers(value)

    def validate_allowed_tools(self, value: list) -> list[str]:
        return _clean_tools(value)

    def validate_timezone(self, value: str) -> str:
        if value not in available_timezones():
            raise serializers.ValidationError("Unknown timezone.")
        return value


class TemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = SkillTemplate
        fields = ["id", "name", "description", "triggers", "steps", "allowed_tools"]


class SampleSerializer(serializers.ModelSerializer):
    situation = serializers.CharField(max_length=200, trim_whitespace=True)
    reply = serializers.CharField(max_length=2000, trim_whitespace=True)

    class Meta:
        model = SampleReply
        fields = ["id", "situation", "reply", "created_at"]
        read_only_fields = ["id", "created_at"]


class TestRunSerializer(serializers.Serializer):
    input = serializers.CharField(max_length=2000, required=False, allow_blank=True)


def _skill(workspace, skill_id) -> Skill:
    skill = Skill.objects.for_workspace(workspace).filter(pk=skill_id).first()
    if skill is None:
        raise NotFound()
    return skill


def _limit(exc: PlanLimitReached) -> Response:
    return Response({"detail": str(exc), "code": "plan_limit"}, status=403)


@api_view(["GET", "POST"])
def skill_list(request: Request, workspace_id) -> Response:
    if request.method == "GET":
        membership = require_membership(request, workspace_id)
        skills = Skill.objects.for_workspace(membership.workspace)
        return Response(SkillSerializer(skills, many=True).data)
    membership = require_writer(request, workspace_id)
    body = SkillSerializer(data=request.data)
    body.is_valid(raise_exception=True)
    try:
        skill = services.create_skill(
            workspace=membership.workspace, user=request.user, **body.validated_data
        )
    except PlanLimitReached as exc:
        return _limit(exc)
    record("skill.created", request=request, workspace=membership.workspace, skill=str(skill.pk))
    return Response(SkillSerializer(skill).data, status=status.HTTP_201_CREATED)


@api_view(["GET", "PATCH", "DELETE"])
def skill_detail(request: Request, workspace_id, skill_id) -> Response:
    if request.method == "GET":
        membership = require_membership(request, workspace_id)
        return Response(SkillSerializer(_skill(membership.workspace, skill_id)).data)
    membership = require_writer(request, workspace_id)
    skill = _skill(membership.workspace, skill_id)
    if request.method == "DELETE":
        skill.delete()
        record("skill.deleted", request=request, workspace=membership.workspace, skill=skill_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
    body = SkillSerializer(skill, data=request.data, partial=True)
    body.is_valid(raise_exception=True)
    body.save()
    record("skill.updated", request=request, workspace=membership.workspace, skill=str(skill.pk))
    return Response(body.data)


@api_view(["POST"])
def skill_test_run(request: Request, workspace_id, skill_id) -> Response:
    membership = require_writer(request, workspace_id)
    skill = _skill(membership.workspace, skill_id)
    body = TestRunSerializer(data=request.data)
    body.is_valid(raise_exception=True)
    result = services.dry_run(
        skill=skill, user=request.user, text=body.validated_data.get("input", "")
    )
    return Response(result)


@api_view(["GET"])
def template_list(request: Request, workspace_id) -> Response:
    require_membership(request, workspace_id)
    return Response(
        TemplateSerializer(SkillTemplate.objects.filter(published=True), many=True).data
    )


@api_view(["POST"])
def template_copy(request: Request, workspace_id, template_id) -> Response:
    membership = require_writer(request, workspace_id)
    template = SkillTemplate.objects.filter(pk=template_id, published=True).first()
    if template is None:
        raise NotFound()
    try:
        skill = services.copy_template(
            workspace=membership.workspace, user=request.user, template=template
        )
    except PlanLimitReached as exc:
        return _limit(exc)
    record("skill.created", request=request, workspace=membership.workspace, skill=str(skill.pk))
    return Response(SkillSerializer(skill).data, status=status.HTTP_201_CREATED)


@api_view(["GET", "POST"])
def sample_list(request: Request, workspace_id) -> Response:
    if request.method == "GET":
        membership = require_membership(request, workspace_id)
        samples = SampleReply.objects.for_workspace(membership.workspace).filter(user=request.user)
        return Response(SampleSerializer(samples, many=True).data)
    membership = require_writer(request, workspace_id)
    body = SampleSerializer(data=request.data)
    body.is_valid(raise_exception=True)
    sample = services.save_sample(
        workspace=membership.workspace, user=request.user, **body.validated_data
    )
    return Response(SampleSerializer(sample).data, status=status.HTTP_201_CREATED)


@api_view(["PATCH", "DELETE"])
def sample_detail(request: Request, workspace_id, sample_id) -> Response:
    membership = require_writer(request, workspace_id)
    sample = (
        SampleReply.objects.for_workspace(membership.workspace)
        .filter(pk=sample_id, user=request.user)
        .first()
    )
    if sample is None:
        raise NotFound()
    if request.method == "DELETE":
        sample.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    body = SampleSerializer(sample, data=request.data, partial=True)
    body.is_valid(raise_exception=True)
    sample = body.save()
    sample.embedding = embed(f"{sample.situation}\n{sample.reply}")
    sample.save(update_fields=["embedding", "updated_at"])
    return Response(SampleSerializer(sample).data)
