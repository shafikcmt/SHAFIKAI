from django.conf import settings
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record
from usage.models import KeySource
from usage.services import usage_summary
from workspaces.access import get_workspace

from . import crypto
from .base import CompletionRequest
from .models import ProviderCredential
from .registry import MODELS
from .router import Route, available_models
from .services import provider_for

BYOK_PROVIDERS = sorted({m.provider for m in MODELS.values() if m.provider != "mock"})


class ModelsView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        return Response(available_models(workspace))


class UsageView(APIView):
    def get(self, request, ws):
        return Response(usage_summary(get_workspace(request, ws)))


class CredentialIn(serializers.Serializer):
    provider = serializers.ChoiceField(choices=BYOK_PROVIDERS)
    api_key = serializers.CharField(
        min_length=8, max_length=512, write_only=True, trim_whitespace=True
    )


def _public(c: ProviderCredential) -> dict:
    return {"provider": c.provider, "last4": c.last4, "created_at": c.created_at}


class CredentialListView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws, admin=True)
        return Response([_public(c) for c in workspace.credentials.order_by("provider")])

    def post(self, request, ws):
        workspace = get_workspace(request, ws, admin=True)
        s = CredentialIn(data=request.data)
        s.is_valid(raise_exception=True)
        key = s.validated_data["api_key"]
        cred, _ = ProviderCredential.objects.update_or_create(
            workspace=workspace,
            provider=s.validated_data["provider"],
            defaults={
                "encrypted_key": crypto.encrypt(key),
                "last4": key[-4:],
                "created_by": request.user,
            },
        )
        record(
            "credential.saved",
            request=request,
            actor=request.user,
            workspace=workspace,
            provider=cred.provider,
        )
        return Response(_public(cred), status=201)  # the key is never echoed back


class CredentialDetailView(APIView):
    def delete(self, request, ws, provider):
        workspace = get_workspace(request, ws, admin=True)
        deleted, _ = ProviderCredential.objects.filter(
            workspace=workspace, provider=provider
        ).delete()
        if not deleted:
            return Response(status=404)
        record(
            "credential.deleted",
            request=request,
            actor=request.user,
            workspace=workspace,
            provider=provider,
        )
        return Response(status=204)


class CredentialTestView(APIView):
    """Tiny live call with the saved key. Never returns or logs the key."""

    def post(self, request, ws, provider):
        workspace = get_workspace(request, ws, admin=True)
        cred = ProviderCredential.objects.filter(workspace=workspace, provider=provider).first()
        if cred is None:
            return Response(status=404)
        if not settings.AI_ALLOW_LIVE_CALLS:
            return Response({"ok": False, "detail": "Live AI calls are disabled on this server."})
        spec = next(m for m in MODELS.values() if m.provider == provider)
        try:
            route = Route(spec, KeySource.BYOK, crypto.decrypt(cred.encrypted_key))
            provider_for(route).complete(CompletionRequest(spec.id, "ping", max_tokens=5))
        except Exception:
            return Response({"ok": False, "detail": "The provider rejected this key."})
        return Response({"ok": True})
