from django.conf import settings
from rest_framework import serializers, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from usage.services import PlanLimitReached
from workspaces.permissions import require_membership

from . import services
from .models import Device


class DeviceStartThrottle(AnonRateThrottle):
    scope = "device_start"


class DeviceTokenThrottle(AnonRateThrottle):
    scope = "device_token"


class StartInput(serializers.Serializer):
    name = serializers.CharField(max_length=64, trim_whitespace=True)
    platform = serializers.ChoiceField(choices=Device.Platform.choices)


class DeviceSerializer(serializers.ModelSerializer):
    active = serializers.BooleanField(read_only=True)

    class Meta:
        model = Device
        fields = ["id", "name", "platform", "created_at", "last_seen_at", "revoked_at", "active"]


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([DeviceStartThrottle])
def start(request: Request) -> Response:
    """Step 1 (desktop app): get a code to show and a page to open."""
    data = StartInput(data=request.data)
    data.is_valid(raise_exception=True)
    device_code, activation = services.start(**data.validated_data)
    uri = services.verification_uri()
    return Response(
        {
            "device_code": device_code,
            "user_code": activation.user_code,
            "verification_uri": uri,
            "verification_uri_complete": f"{uri}?code={activation.user_code}",
            "expires_in": settings.DEVICE_CODE_TTL_SECONDS,
            "interval": settings.DEVICE_POLL_INTERVAL_SECONDS,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([DeviceTokenThrottle])
def token(request: Request) -> Response:
    """Step 3 (desktop app): poll until the person approves, then get the device token."""
    try:
        secret, device = services.exchange(str(request.data.get("device_code", "")))
    except services.DeviceFlowError as exc:
        return Response({"error": exc.code, "detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(
        {
            "access_token": secret,
            "token_type": "Device",
            "device": DeviceSerializer(device).data,
            "workspace_id": str(device.workspace_id),
        }
    )


@api_view(["GET", "POST"])
def activate(request: Request) -> Response:
    """Step 2 (web, logged in): look at a code, then approve or deny it."""
    if request.method == "GET":
        activation = services.pending(request.query_params.get("code", ""))
        if activation is None:
            raise NotFound("This code is wrong or has expired.")
        return Response(
            {
                "user_code": activation.user_code,
                "name": activation.name,
                "platform": activation.platform,
                "expires_at": activation.expires_at,
            }
        )
    membership = require_membership(request, request.data.get("workspace_id"))
    try:
        activation = services.decide(
            user_code=str(request.data.get("code", "")),
            user=request.user,
            workspace=membership.workspace,
            approve=bool(request.data.get("approve")),
            request=request,
        )
    except PlanLimitReached as exc:
        return Response(
            {"detail": str(exc), "code": "device_limit"}, status=status.HTTP_400_BAD_REQUEST
        )
    if activation is None:
        raise NotFound("This code is wrong or has expired.")
    return Response({"status": activation.status})


@api_view(["GET"])
def device_list(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    devices = Device.objects.for_workspace(membership.workspace).filter(user=request.user)
    return Response(DeviceSerializer(devices[:50], many=True).data)


@api_view(["POST"])
def device_revoke(request: Request, workspace_id, device_id) -> Response:
    membership = require_membership(request, workspace_id)
    device = (
        Device.objects.for_workspace(membership.workspace)
        .filter(pk=device_id, user=request.user)
        .first()
    )
    if device is None:
        raise NotFound()
    return Response(DeviceSerializer(services.revoke(device, request=request)).data)


@api_view(["GET", "DELETE"])
def device_self(request: Request) -> Response:
    """For the desktop app itself: who am I, and sign out (revokes this device)."""
    device = request.auth
    if not isinstance(device, Device):
        raise NotFound()
    if request.method == "DELETE":
        services.revoke(device, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)
    return Response(DeviceSerializer(device).data)
