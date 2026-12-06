from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from .models import Membership, Role, Workspace

WRITE_ROLES = {Role.OWNER, Role.ADMIN, Role.MEMBER}
ADMIN_ROLES = {Role.OWNER, Role.ADMIN}


def get_workspace(request, pk, *, write: bool = False, admin: bool = False) -> Workspace:
    """404 if the caller is not a member (no existence leak); 403 if the role is too low."""
    ws = get_object_or_404(Workspace.objects.for_user(request.user), pk=pk)
    role = Membership.objects.get(workspace=ws, user=request.user).role
    if admin and role not in ADMIN_ROLES:
        raise PermissionDenied("Admin role required.")
    if write and role not in WRITE_ROLES:
        raise PermissionDenied("Your role is read-only.")
    return ws
