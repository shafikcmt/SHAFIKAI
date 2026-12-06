from django.conf import settings

from .base import BillingProvider
from .mock import MockProvider
from .paddle import PaddleProvider
from .sslcommerz import SslcommerzProvider


class BillingDisabled(Exception):
    pass


def get_provider(name: str) -> BillingProvider:
    if settings.BILLING_MODE != "sandbox":
        raise BillingDisabled("Billing is not enabled on this server.")
    providers = {"paddle": PaddleProvider, "sslcommerz": SslcommerzProvider}
    if settings.BILLING_MOCK_PROVIDER:
        providers["mock"] = MockProvider
    if name not in providers:
        raise BillingDisabled(f"Unknown billing provider {name!r}")
    return providers[name]()


def provider_for_currency(currency: str) -> BillingProvider:
    if settings.BILLING_MOCK_PROVIDER:
        return get_provider("mock")
    return get_provider({"BDT": "sslcommerz", "USD": "paddle"}[currency])
