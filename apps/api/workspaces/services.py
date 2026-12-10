from django.db import transaction

from accounts.models import User

from .models import Membership, Role, Workspace


@transaction.atomic
def create_personal_workspace(user: User) -> Workspace:
    name = (user.first_name or user.email.split("@")[0]).strip()[:100] or "My"
    workspace = Workspace.objects.create(name=f"{name}'s workspace", is_personal=True)
    Membership.objects.create(workspace=workspace, user=user, role=Role.OWNER)
    return workspace


def workspaces_for(user: User):
    return Workspace.objects.filter(memberships__user=user).order_by("created_at")


def membership_for(user: User, workspace_id) -> Membership | None:
    return (
        Membership.objects.select_related("workspace")
        .filter(user=user, workspace_id=workspace_id)
        .first()
    )
