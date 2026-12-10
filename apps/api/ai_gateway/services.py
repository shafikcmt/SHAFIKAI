"""The one path for AI calls: route → reserve → call provider → settle usage.

Rules (CLAUDE.md 6–8): budget check before every call, usage event after, provider and model
recorded. If a workspace has its own key for a vendor, that key is used and a failure is
reported, never retried on the platform key.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from django.conf import settings
from django.utils import timezone

from usage import services as usage
from usage.models import KeySource, UsageEvent
from workspaces.models import Workspace

from .crypto import decrypt, encrypt
from .models import AIModel, ProviderCredential, Vendor
from .providers import (
    CompletionRequest,
    CompletionResult,
    Message,
    MockProvider,
    Provider,
    ProviderError,
    ToolSpec,
)
from .providers.litellm_provider import LiteLLMProvider


class RouteError(Exception):
    """The model cannot be used right now. The message is safe to show."""


@dataclass(frozen=True)
class Route:
    model: AIModel
    provider: Provider
    key_source: str
    api_key: str | None = field(default=None, repr=False)


def provider_for(vendor: str) -> Provider:
    if vendor == Vendor.MOCK:
        return MockProvider()
    if not settings.AI_ALLOW_LIVE_CALLS:
        raise RouteError("Live AI calls are turned off on this server.")
    return LiteLLMProvider(provider_label=vendor)


def credential_for(workspace: Workspace, vendor: str) -> ProviderCredential | None:
    return ProviderCredential.objects.for_workspace(workspace).filter(vendor=vendor).first()


def route(workspace: Workspace, model: AIModel) -> Route:
    if not model.enabled:
        raise RouteError("This model is turned off.")
    credential = credential_for(workspace, model.vendor)
    if credential is not None:
        return Route(
            model=model,
            provider=provider_for(model.vendor),
            key_source=KeySource.BYOK,
            api_key=decrypt(credential.encrypted_key),
        )
    if model.allow_platform_key:
        return Route(
            model=model, provider=provider_for(model.vendor), key_source=KeySource.PLATFORM
        )
    raise RouteError(f"{model.display_name} needs your own API key. Add it in Settings → AI keys.")


def default_model(workspace: Workspace) -> AIModel | None:
    """The plan's default model when it can run here, otherwise the offline mock model.

    Falling back to the mock model costs nothing, so it never moves a user onto a paid model.
    """
    plan = usage.plan_for(workspace)
    model = plan.default_model if plan and plan.default_model_id else None
    if model and model.enabled and (model.vendor == Vendor.MOCK or settings.AI_ALLOW_LIVE_CALLS):
        return model
    return AIModel.objects.filter(enabled=True, vendor=Vendor.MOCK).first()


def estimate_tokens(messages: tuple[Message, ...], max_output: int) -> int:
    # Rough upper bound (~4 chars per token) plus the full output allowance.
    return sum(len(m.content) // 4 + 4 for m in messages) + max_output


@dataclass
class StreamOutcome:
    """Filled in while streaming, read by the caller after the iterator ends."""

    content: str = ""
    tool_calls: tuple = ()
    outcome: str = UsageEvent.Outcome.OK
    error: str | None = None
    event: UsageEvent | None = None


@dataclass
class PreparedCall:
    """A routed call with its usage already reserved. Run it with `run()`."""

    route: Route
    model: AIModel
    messages: tuple[Message, ...]
    purpose: str
    tools: tuple[ToolSpec, ...]
    reservation: object = field(repr=False)


def prepare(
    *,
    workspace: Workspace,
    user,
    model: AIModel,
    messages: tuple[Message, ...],
    purpose: str = "chat",
    tools: tuple[ToolSpec, ...] = (),
) -> PreparedCall:
    """Route and reserve. Raises RouteError or usage.LimitExceeded before anything is sent."""
    r = route(workspace, model)
    reservation = usage.reserve(
        workspace=workspace,
        user=user,
        model_key=model.key,
        key_source=r.key_source,
        tokens=estimate_tokens(messages, model.max_output_tokens),
    )
    return PreparedCall(
        route=r,
        model=model,
        messages=messages,
        purpose=purpose,
        tools=tools,
        reservation=reservation,
    )


def release(call: PreparedCall) -> None:
    usage.release(call.reservation)


def run(
    call: PreparedCall,
    outcome: StreamOutcome,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> Iterator[str]:
    """Yield text deltas. Provider errors land in `outcome`; usage is always settled."""
    r, model = call.route, call.model
    request = CompletionRequest(
        model=model.provider_model,
        messages=call.messages,
        max_tokens=model.max_output_tokens,
        tools=call.tools,
        api_key=r.api_key,
    )
    parts: list[str] = []
    result: CompletionResult | None = None
    try:
        for chunk in r.provider.stream(request):
            if is_cancelled():
                outcome.outcome = UsageEvent.Outcome.CANCELLED
                break
            if chunk.result is not None:
                result = chunk.result
            elif chunk.delta:
                parts.append(chunk.delta)
                yield chunk.delta
    except ProviderError as exc:
        outcome.outcome = UsageEvent.Outcome.ERROR
        outcome.error = str(exc)
    except GeneratorExit:
        # The client went away mid-stream: settle what was produced.
        outcome.outcome = UsageEvent.Outcome.CANCELLED
        raise
    finally:
        outcome.content = "".join(parts)
        outcome.tool_calls = result.tool_calls if result is not None else ()
        if result is not None:
            input_tokens, output_tokens = result.input_tokens, result.output_tokens
        else:
            input_tokens = estimate_tokens(call.messages, 0)
            output_tokens = len(outcome.content) // 4 + (1 if outcome.content else 0)
        outcome.event = usage.settle(
            call.reservation,
            purpose=call.purpose,
            provider=result.provider if result else r.provider.name,
            provider_model=model.provider_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_micros=model.cost_micros(input_tokens, output_tokens),
            outcome=outcome.outcome,
        )


def complete(
    *,
    workspace: Workspace,
    user,
    model: AIModel,
    messages: tuple[Message, ...],
    purpose: str = "chat",
    tools: tuple[ToolSpec, ...] = (),
) -> StreamOutcome:
    call = prepare(
        workspace=workspace,
        user=user,
        model=model,
        messages=messages,
        purpose=purpose,
        tools=tools,
    )
    outcome = StreamOutcome()
    for _ in run(call, outcome):
        pass
    return outcome


def save_credential(*, workspace: Workspace, user, vendor: str, api_key: str, label: str = ""):
    credential, _ = ProviderCredential.objects.update_or_create(
        workspace=workspace,
        vendor=vendor,
        defaults={
            "encrypted_key": encrypt(api_key),
            "last4": api_key[-4:],
            "label": label,
            "created_by": user,
            "last_tested_at": None,
            "last_test_ok": None,
        },
    )
    return credential


def test_credential(*, credential: ProviderCredential, user) -> tuple[bool, str]:
    """Send a tiny request with the saved key through the normal gateway path."""
    model = AIModel.objects.filter(vendor=credential.vendor, enabled=True).first()
    ok, message = False, "No model is set up for this provider yet."
    try:
        provider_for(credential.vendor)
    except RouteError as exc:
        model, message = None, str(exc)
    if model is not None:
        try:
            result = complete(
                workspace=credential.workspace,
                user=user,
                model=model,
                messages=(Message(role="user", content="Reply with OK."),),
                purpose="credential_test",
            )
        except (RouteError, usage.LimitExceeded) as exc:
            result, message = None, str(exc)
        if result is not None:
            ok = result.outcome == UsageEvent.Outcome.OK
            message = "The key works." if ok else (result.error or "The test failed.")
    credential.last_tested_at = timezone.now()
    credential.last_test_ok = ok
    credential.save(update_fields=["last_tested_at", "last_test_ok", "updated_at"])
    return ok, message


__all__ = [
    "PreparedCall",
    "Route",
    "RouteError",
    "StreamOutcome",
    "complete",
    "default_model",
    "route",
    "save_credential",
    "prepare",
    "run",
    "test_credential",
]
