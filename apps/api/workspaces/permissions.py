from rest_framework.exceptions import NotFound
from rest_framework.request import Request

from .models import Membership
from .services import membership_for


def require_membership(request: Request, workspace_id) -> Membership:
    """Return the caller's membership or 404 (never 403, so workspace ids are not confirmed)."""
    membership = membership_for(request.user, workspace_id)
    if membership is None:
        raise NotFound()
    return membership
