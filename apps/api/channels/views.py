import hmac
import logging

from django.conf import settings
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record
from workspaces.access import get_workspace

from . import linking
from .bot import handle_update
from .models import TelegramLink, TelegramUpdate

log = logging.getLogger(__name__)


@api_view(["POST"])
@authentication_classes([])  # authenticated by the shared secret header instead of session/CSRF
@permission_classes([AllowAny])
def telegram_webhook(request):
    secret = settings.TELEGRAM_WEBHOOK_SECRET
    if settings.TELEGRAM_MODE == "disabled" or not secret:
        return Response({"detail": "Not found"}, status=404)  # fail closed
    given = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(given, secret):
        return Response({"detail": "Forbidden"}, status=403)
    update = request.data if isinstance(request.data, dict) else {}
    update_id = update.get("update_id")
    if not isinstance(update_id, int):
        return Response({"detail": "Bad update"}, status=400)
    try:
        with transaction.atomic():
            TelegramUpdate.objects.create(update_id=update_id)
    except IntegrityError:
        return Response({"ok": True, "duplicate": True})  # Telegram retried: do nothing
    try:
        handle_update(update)
        TelegramUpdate.objects.filter(pk=update_id).update(status="done")
    except Exception:
        # Never ask Telegram to retry: the update id is already consumed, retries would be ignored.
        log.exception("telegram update %s failed", update_id)
        TelegramUpdate.objects.filter(pk=update_id).update(status="failed")
    return Response({"ok": True})


def _link_data(link: TelegramLink) -> dict:
    return {"id": link.id, "username": link.username, "created_at": link.created_at}


class TelegramStatusView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        return Response(
            {
                "enabled": settings.TELEGRAM_MODE != "disabled",
                "mode": settings.TELEGRAM_MODE,
                "bot_username": settings.TELEGRAM_BOT_USERNAME,
                "links": [_link_data(link) for link in workspace.telegram_links.all()],
            }
        )


class LinkCodeView(APIView):
    def post(self, request, ws):
        workspace = get_workspace(request, ws, admin=True)
        if settings.TELEGRAM_MODE == "disabled":
            return Response({"detail": "Telegram is not enabled on this server."}, status=503)
        code, ttl = linking.create_code(workspace, request.user)
        record(
            "telegram.link_code_created", request=request, actor=request.user, workspace=workspace
        )
        bot = settings.TELEGRAM_BOT_USERNAME
        return Response(
            {
                "code": code,
                "expires_in": ttl,
                "deep_link": f"https://t.me/{bot}?start={code}" if bot else "",
            },
            status=201,
        )


class UnlinkView(APIView):
    def delete(self, request, ws, link_id):
        workspace = get_workspace(request, ws, admin=True)
        link = get_object_or_404(TelegramLink.objects.filter(workspace=workspace), pk=link_id)
        link.delete()
        record("telegram.unlinked", request=request, actor=request.user, workspace=workspace)
        return Response(status=204)
