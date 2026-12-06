from django.conf import settings


def client_ip(request) -> str | None:
    """Real client IP. X-Forwarded-For is trusted ONLY as far as TRUSTED_PROXY_COUNT says
    (the number of reverse proxies we control); with 0 it is ignored, so it cannot be spoofed
    to dodge throttles or forge audit IPs. Mirrors DRF's NUM_PROXIES semantics."""
    if request is None:
        return None
    remote = request.META.get("REMOTE_ADDR")
    n = settings.TRUSTED_PROXY_COUNT
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if n <= 0 or not xff:
        return remote
    hops = [h.strip() for h in xff.split(",") if h.strip()]
    return hops[-n] if len(hops) >= n else (hops[0] if hops else remote)
