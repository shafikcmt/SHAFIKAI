from rest_framework import serializers

from .models import AIModel, ProviderCredential, Vendor


class AIModelSerializer(serializers.ModelSerializer):
    usable = serializers.SerializerMethodField()
    needs_key = serializers.SerializerMethodField()

    class Meta:
        model = AIModel
        fields = ["key", "display_name", "vendor", "max_output_tokens", "usable", "needs_key"]

    def _vendors(self) -> set[str]:
        return self.context.get("byok_vendors", set())

    def get_needs_key(self, obj: AIModel) -> bool:
        return not obj.allow_platform_key and obj.vendor not in self._vendors()

    def get_usable(self, obj: AIModel) -> bool:
        live_ok = obj.vendor == Vendor.MOCK or self.context.get("live_calls", False)
        return live_ok and not self.get_needs_key(obj)


class CredentialSerializer(serializers.ModelSerializer):
    """Read view. The key itself is never returned, only its last 4 characters."""

    class Meta:
        model = ProviderCredential
        fields = ["id", "vendor", "label", "last4", "created_at", "last_tested_at", "last_test_ok"]


class CredentialCreateSerializer(serializers.Serializer):
    vendor = serializers.ChoiceField(choices=Vendor.choices)
    api_key = serializers.CharField(min_length=8, max_length=500, trim_whitespace=True)
    label = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
