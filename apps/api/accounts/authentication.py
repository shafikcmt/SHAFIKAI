from rest_framework.authentication import BaseAuthentication, CSRFCheck
from rest_framework.exceptions import PermissionDenied


class CsrfForAnonymous(BaseAuthentication):
    """Authenticates nobody, but enforces Django's CSRF check on unsafe methods.

    DRF only checks CSRF for session-authenticated users, which would leave login, signup and
    password reset open to login-CSRF. Views for anonymous callers use this instead of [].
    """

    def authenticate(self, request):
        def dummy_get_response(_request):  # pragma: no cover - never called
            return None

        check = CSRFCheck(dummy_get_response)
        check.process_request(request)
        reason = check.process_view(request, None, (), {})
        if reason:
            raise PermissionDenied(f"CSRF Failed: {reason}")
        return None
