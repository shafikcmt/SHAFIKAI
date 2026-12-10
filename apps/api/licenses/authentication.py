from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, NotFound, PermissionDenied

from . import services

# What a desktop device may call: chat, voice, approvals and read-only profile data.
# Everything else (billing, mail, settings, members, devices of others) stays web-only.
DEVICE_ROUTES: dict[str, set[str]] = {
    "auth-me": {"GET"},
    "workspace-usage": {"GET"},
    "ai-models": {"GET"},
    "persona": {"GET"},
    "conversation-list": {"GET", "POST"},
    "conversation-detail": {"GET"},
    "conversation-send": {"POST"},
    "conversation-cancel": {"POST"},
    "approvals": {"GET"},
    "approval-approve": {"POST"},
    "approval-reject": {"POST"},
    "voice-status": {"GET"},
    "voice-transcribe": {"POST"},
    "device-self": {"GET", "DELETE"},
}


class DeviceTokenAuthentication(BaseAuthentication):
    """`Authorization: Device <token>` from the desktop app.

    The token is bound to one person and one workspace, and only works on DEVICE_ROUTES.
    Browsers never send it on their own, so CSRF does not apply.
    """

    keyword = "Device"

    def authenticate(self, request):
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header.startswith(f"{self.keyword} "):
            return None
        device = services.device_for_token(header[len(self.keyword) + 1 :].strip())
        if device is None:
            raise AuthenticationFailed("This device was signed out. Sign in again.")
        match = getattr(request._request, "resolver_match", None)
        name = match.url_name if match else None
        if request.method not in DEVICE_ROUTES.get(name, set()):
            raise PermissionDenied("This is not available from the desktop app.")
        workspace_id = match.kwargs.get("workspace_id")
        if workspace_id is not None and str(workspace_id) != str(device.workspace_id):
            raise NotFound()
        return device.user, device

    def authenticate_header(self, request) -> str | None:
        # 401 (with WWW-Authenticate) only for desktop calls, so the app knows to sign in
        # again. Browser calls keep the session's 403, as before.
        if request.META.get("HTTP_AUTHORIZATION", "").startswith(f"{self.keyword} "):
            return self.keyword
        return None
