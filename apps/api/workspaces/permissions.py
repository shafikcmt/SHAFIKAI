from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request

from .models import Membership, Role
from .services import membership_for


def require_membership(request: Request, workspace_id) -> Membership:
    """Return the caller's membership or 404 (never 403, so workspace ids are not confirmed)."""
    membership = membership_for(request.user, workspace_id)
    if membership is None:
        raise NotFound()
    return membership


def require_writer(request: Request, workspace_id) -> Membership:
    """Membership that may change data (not a viewer). 404 for non-members, 403 for viewers."""
    membership = require_membership(request, workspace_id)
    if membership.role == Role.VIEWER:
        raise PermissionDenied("Viewers can only look, not change anything.")
    return membership
