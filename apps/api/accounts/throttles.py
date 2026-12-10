from rest_framework.throttling import SimpleRateThrottle


class _IPThrottle(SimpleRateThrottle):
    """Rate limit by client IP, for anonymous and logged-in callers alike."""

    def get_cache_key(self, request, view) -> str:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginThrottle(_IPThrottle):
    scope = "login"


class SignupThrottle(_IPThrottle):
    scope = "signup"


class PasswordResetThrottle(_IPThrottle):
    scope = "password_reset"
