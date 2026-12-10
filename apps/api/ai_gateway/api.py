"""Workspace-scoped endpoints: model list and BYOK credentials."""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from audit.services import record
from workspaces.models import Role
from workspaces.permissions import require_membership

from . import services
from .models import AIModel, ProviderCredential
from .serializers import AIModelSerializer, CredentialCreateSerializer, CredentialSerializer

MANAGERS = (Role.OWNER, Role.ADMIN)


@api_view(["GET"])
def model_list(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    vendors = set(
        ProviderCredential.objects.for_workspace(membership.workspace).values_list(
            "vendor", flat=True
        )
    )
    default = services.default_model(membership.workspace)
    ctx = {"byok_vendors": vendors, "live_calls": settings.AI_ALLOW_LIVE_CALLS}
    models = AIModel.objects.filter(enabled=True)
    return Response(
        {
            "default": default.key if default else None,
            "models": AIModelSerializer(models, many=True, context=ctx).data,
        }
    )


@api_view(["GET", "POST"])
def credential_list(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    workspace = membership.workspace
    if request.method == "GET":
        creds = ProviderCredential.objects.for_workspace(workspace).order_by("vendor")
        return Response(CredentialSerializer(creds, many=True).data)
    if membership.role not in MANAGERS:
        return Response({"detail": "Only owners and admins can manage API keys."}, status=403)
    data = CredentialCreateSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    try:
        credential = services.save_credential(
            workspace=workspace, user=request.user, **data.validated_data
        )
    except ImproperlyConfigured:
        return Response(
            {"detail": "Saving API keys is not set up on this server yet."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    record(
        "ai.credential.saved",
        request=request,
        workspace=workspace,
        vendor=credential.vendor,
        last4=credential.last4,
    )
    return Response(CredentialSerializer(credential).data, status=status.HTTP_201_CREATED)


def _credential(membership, credential_id) -> ProviderCredential:
    credential = (
        ProviderCredential.objects.for_workspace(membership.workspace)
        .filter(pk=credential_id)
        .first()
    )
    if credential is None:
        raise NotFound()
    return credential


@api_view(["DELETE"])
def credential_detail(request: Request, workspace_id, credential_id) -> Response:
    membership = require_membership(request, workspace_id)
    credential = _credential(membership, credential_id)
    if membership.role not in MANAGERS:
        return Response({"detail": "Only owners and admins can manage API keys."}, status=403)
    record(
        "ai.credential.deleted",
        request=request,
        workspace=membership.workspace,
        vendor=credential.vendor,
    )
    credential.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
def credential_test(request: Request, workspace_id, credential_id) -> Response:
    membership = require_membership(request, workspace_id)
    credential = _credential(membership, credential_id)
    if membership.role not in MANAGERS:
        return Response({"detail": "Only owners and admins can manage API keys."}, status=403)
    ok, message = services.test_credential(credential=credential, user=request.user)
    return Response({"ok": ok, "message": message})
