import uuid

from django.conf import settings
from django.db import models

from workspaces.models import WorkspaceScopedModel


class Vendor(models.TextChoices):
    MOCK = "mock", "Mock (testing)"
    OPENAI = "openai", "OpenAI"
    ANTHROPIC = "anthropic", "Anthropic"
    GEMINI = "gemini", "Google Gemini"
    OLLAMA = "ollama", "Ollama"


class AIModel(models.Model):
    """Model registry, edited in the admin. Prices in micro-USD per 1M tokens (integers)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    key = models.SlugField(max_length=64, unique=True, help_text="Stable id used by the app.")
    display_name = models.CharField(max_length=100)
    vendor = models.CharField(max_length=16, choices=Vendor.choices)
    provider_model = models.CharField(
        max_length=120, help_text="Name passed to the provider, e.g. anthropic/claude-haiku-…"
    )
    input_price_micros_per_mtok = models.PositiveBigIntegerField(default=0)
    output_price_micros_per_mtok = models.PositiveBigIntegerField(default=0)
    max_output_tokens = models.PositiveIntegerField(default=1024)
    allow_platform_key = models.BooleanField(
        default=False, help_text="May run on the platform's own API key (platform pays)."
    )
    private_data_ok = models.BooleanField(
        default=False,
        help_text=(
            "The provider's terms for this model do not allow training on prompts (paid tier, "
            "enterprise or local). Only these models may read private data such as mail."
        ),
    )
    enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_name"]

    def __str__(self) -> str:
        return self.display_name

    def cost_micros(self, input_tokens: int, output_tokens: int) -> int:
        return (
            input_tokens * self.input_price_micros_per_mtok
            + output_tokens * self.output_price_micros_per_mtok
        ) // 1_000_000


class ProviderCredential(WorkspaceScopedModel):
    """A workspace's own API key (BYOK). Stored encrypted, never returned after saving."""

    vendor = models.CharField(max_length=16, choices=Vendor.choices)
    label = models.CharField(max_length=60, blank=True)
    encrypted_key = models.TextField()
    last4 = models.CharField(max_length=4)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    last_tested_at = models.DateTimeField(null=True, blank=True)
    last_test_ok = models.BooleanField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace", "vendor"], name="uniq_credential_vendor"),
        ]
