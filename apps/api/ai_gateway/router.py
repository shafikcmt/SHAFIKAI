"""Model routing. Rule: NEVER silently fall back from BYOK/free to a platform-paid model."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from usage.models import KeySource

from . import crypto
from .models import ProviderCredential
from .registry import MODELS, ModelSpec, get_model


class RoutingError(Exception):
    """Requested model cannot be used by this workspace. The caller must surface it."""


@dataclass(frozen=True)
class Route:
    spec: ModelSpec
    key_source: str
    api_key: str | None


def default_model_id(workspace) -> str:
    return settings.PLAN_DEFAULT_MODELS[workspace.plan]


def available_models(workspace) -> list[dict]:
    keys = set(workspace.credentials.values_list("provider", flat=True))
    out = []
    for spec in MODELS.values():
        if spec.is_mock:
            source = KeySource.PLATFORM
        elif spec.provider in keys:
            source = KeySource.BYOK
        elif workspace.plan in spec.plans:
            source = KeySource.PLATFORM
        else:
            source = None
        live_ok = spec.is_mock or settings.AI_ALLOW_LIVE_CALLS
        out.append(
            {
                "id": spec.id,
                "label": spec.label,
                "provider": spec.provider,
                "key_source": source,
                "available": source is not None and live_ok,
                "default": spec.id == default_model_id(workspace),
            }
        )
    return out


def resolve(workspace, model_id: str | None) -> Route:
    spec = get_model(model_id or default_model_id(workspace))
    if spec is None:
        raise RoutingError("Unknown model.")
    if spec.is_mock:
        return Route(spec, KeySource.PLATFORM, None)
    if not settings.AI_ALLOW_LIVE_CALLS:
        raise RoutingError("Live AI calls are disabled on this server.")
    cred = ProviderCredential.objects.filter(workspace=workspace, provider=spec.provider).first()
    if cred is not None:
        return Route(spec, KeySource.BYOK, crypto.decrypt(cred.encrypted_key))
    if workspace.plan in spec.plans:
        key = getattr(settings, f"{spec.provider.upper()}_API_KEY", "")
        if not key:
            raise RoutingError("This model is not configured on the server.")
        return Route(spec, KeySource.PLATFORM, key)
    raise RoutingError(
        f"{spec.label} is not included in your plan. Upgrade or add your own {spec.provider} key."
    )
