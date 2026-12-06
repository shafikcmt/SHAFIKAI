import os
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ai_gateway.base import CompletionRequest
from ai_gateway.registry import MODELS
from ai_gateway.router import Route
from ai_gateway.services import provider_for
from usage.models import KeySource


class Command(BaseCommand):
    help = (
        "Operator tool: ONE tiny live call (max 5 tokens, plus one streamed call) through the real "
        "gateway adapter with a TEST key from the VERIFY_LLM_API_KEY env var. Prints latency/tokens, never the key."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--model", default="openai-mini", choices=[m for m in MODELS if m != "mock-1"]
        )

    def handle(self, *args, **opts):
        if not settings.AI_ALLOW_LIVE_CALLS:
            raise CommandError(
                "Set AI_ALLOW_LIVE_CALLS=true for this one run (it is false by default)."
            )
        key = os.environ.get("VERIFY_LLM_API_KEY", "")
        if not key:
            raise CommandError("Set VERIFY_LLM_API_KEY to a low-limit TEST key.")
        spec = MODELS[opts["model"]]
        provider = provider_for(Route(spec, KeySource.BYOK, key))
        req = CompletionRequest(spec.id, "Reply with the single word: pong", max_tokens=5)
        t0 = time.perf_counter()
        res = provider.complete(req)
        self.stdout.write(
            f"complete: provider={res.provider} model={spec.litellm_name} "
            f"latency_ms={(time.perf_counter() - t0) * 1000:.0f} in={res.input_tokens} out={res.output_tokens} "
            f"text={res.text.strip()[:20]!r}"
        )
        t0 = time.perf_counter()
        chunks = list(provider.stream(req))
        final = [c for c in chunks if c.final]
        self.stdout.write(
            f"stream: chunks={len(chunks)} latency_ms={(time.perf_counter() - t0) * 1000:.0f} "
            f"usage_reported={bool(final)}"
        )
        if res.input_tokens <= 0 or res.output_tokens < 0:
            raise CommandError("Provider returned no usable token usage; metering would be wrong.")
        self.stdout.write("LIVE PROVIDER CHECK: PASS")
