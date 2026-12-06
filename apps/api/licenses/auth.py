from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from workspaces.access import WRITE_ROLES
from workspaces.models import Membership

from .models import Device
from .services import hash_secret


class DeviceTokenAuthentication(BaseAuthentication):
    """`Authorization: Bearer sdt_...`. request.user = device owner, request.auth = Device."""

    keyword = b"bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if len(parts) != 2 or parts[0].lower() != self.keyword:
            return None
        try:
            token = parts[1].decode()
        except UnicodeDecodeError:
            raise AuthenticationFailed("Invalid token.") from None
        device = (
            Device.objects.select_related("user", "workspace")
            .filter(token_hash=hash_secret(token), revoked_at__isnull=True)
            .first()
        )
        if device is None or not device.user.is_active:
            raise AuthenticationFailed("Invalid or revoked device token.")
        idle = timezone.now() - (device.last_seen_at or device.created_at)
        if idle > timedelta(days=settings.DESKTOP_TOKEN_IDLE_DAYS):
            raise AuthenticationFailed("Device token expired from inactivity. Sign in again.")
        member = Membership.objects.filter(workspace=device.workspace, user=device.user).first()
        if member is None or member.role not in WRITE_ROLES:
            raise AuthenticationFailed("Device is no longer authorized for this workspace.")
        now = timezone.now()
        if device.last_seen_at is None or now - device.last_seen_at > timedelta(seconds=60):
            Device.objects.filter(pk=device.pk).update(last_seen_at=now)
        return device.user, device

    def authenticate_header(self, request):
        return "Bearer"
