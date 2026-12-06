from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from agents.models import Approval, ApprovalStatus
from agents.services import device_decide, device_report
from agents.views import RunCreateView, _approval_data
from audit.services import record
from voice.views import TranscribeView
from workspaces.access import get_workspace

from .auth import DeviceTokenAuthentication
from .models import Device
from .services import (
    DesktopAuthError,
    device_limit,
    exchange_code,
    issue_code,
    revoke,
    validate_redirect_uri,
)


def _device_data(d: Device) -> dict:
    window = timedelta(seconds=settings.DESKTOP_DEVICE_ONLINE_SECONDS)
    online = d.revoked_at is None and d.last_seen_at and timezone.now() - d.last_seen_at < window
    return {
        "id": d.id,
        "name": d.name,
        "platform": d.platform,
        "created_at": d.created_at,
        "last_seen_at": d.last_seen_at,
        "revoked_at": d.revoked_at,
        "online": bool(online),
    }


def _err(exc: DesktopAuthError) -> Response:
    return Response({"detail": exc.detail, "code": exc.code}, status=exc.status)


# ---- Web (session-authenticated) ----------------------------------------------------------


class AuthorizeIn(serializers.Serializer):
    workspace_id = serializers.UUIDField()
    redirect_uri = serializers.CharField(max_length=200)
    code_challenge = serializers.CharField(max_length=64)
    state = serializers.RegexField(r"^[A-Za-z0-9_-]{8,128}$")


class AuthorizeView(APIView):
    """The signed-in user allows the desktop app; returns the loopback URL to redirect to."""

    def post(self, request):
        s = AuthorizeIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        workspace = get_workspace(request, d["workspace_id"], write=True)
        try:
            redirect_uri = validate_redirect_uri(d["redirect_uri"])
            code = issue_code(workspace=workspace, user=request.user, challenge=d["code_challenge"])
        except DesktopAuthError as exc:
            return _err(exc)
        record("device.authorize_granted", request=request, actor=request.user, workspace=workspace)
        return Response(
            {"redirect": f"{redirect_uri}?{urlencode({'code': code, 'state': d['state']})}"}
        )


class DeviceListView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        qs = Device.objects.filter(workspace=workspace)
        return Response(
            {
                "limit": device_limit(workspace),
                "active": qs.filter(revoked_at__isnull=True).count(),
                "devices": [_device_data(x) for x in qs],
            }
        )


class DeviceDetailView(APIView):
    def delete(self, request, ws, did):
        workspace = get_workspace(request, ws, admin=True)
        device = get_object_or_404(Device.objects.filter(workspace=workspace), pk=did)
        revoke(device, actor=request.user, request=request)
        return Response(status=204)


# ---- Desktop (device-token-authenticated) -------------------------------------------------


class TokenIn(serializers.Serializer):
    code = serializers.CharField(max_length=200)
    code_verifier = serializers.CharField(max_length=200)
    device_name = serializers.CharField(max_length=80, required=False, default="Windows PC")
    platform = serializers.CharField(max_length=32, required=False, default="windows")


class TokenView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "desktop_token"

    def post(self, request):
        s = TokenIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            device, raw = exchange_code(
                code=d["code"],
                verifier=d["code_verifier"],
                name=d["device_name"],
                platform=d["platform"],
                request=request,
            )
        except DesktopAuthError as exc:
            return _err(exc)
        return Response(
            {
                "token": raw,
                "device_id": device.id,
                "workspace_id": device.workspace_id,
                "workspace_name": device.workspace.name,
            },
            status=201,
        )


class DeviceAPIView(APIView):
    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = [IsAuthenticated]


class MeView(DeviceAPIView):
    def get(self, request):
        device: Device = request.auth
        return Response(
            {
                "device": _device_data(device),
                "email": request.user.email,
                "workspace": {
                    "id": device.workspace_id,
                    "name": device.workspace.name,
                    "plan": device.workspace.plan,
                },
            }
        )


class LogoutView(DeviceAPIView):
    def post(self, request):
        revoke(request.auth, actor=request.user, request=request)
        return Response(status=204)


class ChatView(RunCreateView):
    """Agent turn from the desktop app: same limits, same agent, pinned to the device workspace."""

    authentication_classes = [DeviceTokenAuthentication]

    def post(self, request):
        return super().post(request, request.auth.workspace_id)


class TranscribeDesktopView(TranscribeView):
    authentication_classes = [DeviceTokenAuthentication]

    def post(self, request):
        return super().post(request, request.auth.workspace_id)


def _device_approvals(device: Device):
    # Only the device owner's own device-risk approvals, in the device's workspace.
    return Approval.objects.filter(workspace=device.workspace, risk="device", run__user=device.user)


class DeviceApprovalListView(DeviceAPIView):
    def get(self, request):
        qs = _device_approvals(request.auth).filter(
            status__in=[ApprovalStatus.PENDING, ApprovalStatus.APPROVED]
        )
        return Response([_approval_data(a) for a in qs])


class _DecisionView(DeviceAPIView):
    approve = True

    def post(self, request, aid):
        approval = get_object_or_404(_device_approvals(request.auth), pk=aid)
        approval = device_decide(
            approval, approve=self.approve, device=request.auth, request=request
        )
        return Response(_approval_data(approval))


class DeviceApproveView(_DecisionView):
    approve = True


class DeviceRejectView(_DecisionView):
    approve = False


class ResultIn(serializers.Serializer):
    ok = serializers.BooleanField()


class DeviceResultView(DeviceAPIView):
    def post(self, request, aid):
        s = ResultIn(data=request.data)
        s.is_valid(raise_exception=True)
        approval = get_object_or_404(_device_approvals(request.auth), pk=aid)
        approval = device_report(
            approval, ok=s.validated_data["ok"], device=request.auth, request=request
        )
        return Response(_approval_data(approval))
