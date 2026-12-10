from zoneinfo import available_timezones

from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from workspaces.permissions import require_membership, require_writer

from . import services
from .models import Digest, DigestSetting, Reminder


class ReminderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reminder
        fields = ["id", "text", "due_at", "status", "created_at"]
        read_only_fields = ["id", "text", "due_at", "created_at"]

    def validate_status(self, value: str) -> str:
        if value not in (Reminder.Status.DONE, Reminder.Status.CANCELLED):
            raise serializers.ValidationError("You can only mark a reminder done or cancelled.")
        return value


class DigestSettingSerializer(serializers.ModelSerializer):
    hour = serializers.IntegerField(min_value=0, max_value=23)

    class Meta:
        model = DigestSetting
        fields = ["enabled", "hour", "timezone", "last_sent_on"]
        read_only_fields = ["last_sent_on"]

    def validate_timezone(self, value: str) -> str:
        if value not in available_timezones():
            raise serializers.ValidationError("Unknown time zone.")
        return value


class DigestSerializer(serializers.ModelSerializer):
    class Meta:
        model = Digest
        fields = ["for_date", "content", "created_at"]


@api_view(["GET"])
def reminder_list(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    items = Reminder.objects.for_workspace(membership.workspace).filter(user=request.user)
    if request.query_params.get("open") == "1":
        items = items.filter(status__in=[Reminder.Status.SCHEDULED, Reminder.Status.DUE])
    return Response(ReminderSerializer(items[:200], many=True).data)


@api_view(["PATCH", "DELETE"])
def reminder_detail(request: Request, workspace_id, reminder_id) -> Response:
    membership = require_writer(request, workspace_id)
    item = (
        Reminder.objects.for_workspace(membership.workspace)
        .filter(user=request.user, pk=reminder_id)
        .first()
    )
    if item is None:
        raise NotFound()
    if request.method == "DELETE":
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    data = ReminderSerializer(item, data=request.data, partial=True)
    data.is_valid(raise_exception=True)
    data.save()
    return Response(data.data)


@api_view(["GET", "PATCH"])
def digest(request: Request, workspace_id) -> Response:
    if request.method == "PATCH":
        membership = require_writer(request, workspace_id)
    else:
        membership = require_membership(request, workspace_id)
    setting = services.setting_for(membership.workspace, request.user)
    if request.method == "PATCH":
        data = DigestSettingSerializer(setting, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        data.save()
    latest = Digest.objects.for_workspace(membership.workspace).filter(user=request.user).first()
    return Response(
        {
            "setting": DigestSettingSerializer(setting).data,
            "latest": DigestSerializer(latest).data if latest else None,
        }
    )
