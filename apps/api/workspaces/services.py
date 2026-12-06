from django.db import transaction

from .models import Membership, Role, Workspace


@transaction.atomic
def create_personal_workspace(user) -> Workspace:
    name = f"{user.first_name or user.email.split('@')[0]}'s workspace"
    ws = Workspace.objects.create(name=name, is_personal=True)
    Membership.objects.create(workspace=ws, user=user, role=Role.OWNER)
    return ws
