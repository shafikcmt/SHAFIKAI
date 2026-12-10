from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from .models import Membership, Role
from .permissions import require_membership
from .serializers import MemberSerializer, WorkspaceSerializer
from .services import workspaces_for


def _roles(user) -> dict:
    return dict(Membership.objects.filter(user=user).values_list("workspace_id", "role"))


@api_view(["GET"])
def workspace_list(request: Request) -> Response:
    data = WorkspaceSerializer(
        workspaces_for(request.user), many=True, context={"roles": _roles(request.user)}
    ).data
    return Response(data)


@api_view(["GET", "PATCH"])
def workspace_detail(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    workspace = membership.workspace
    ctx = {"roles": {workspace.pk: membership.role}}
    if request.method == "PATCH":
        if membership.role not in (Role.OWNER, Role.ADMIN):
            return Response({"detail": "Only owners and admins can rename."}, status=403)
        serializer = WorkspaceSerializer(workspace, data=request.data, partial=True, context=ctx)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
    return Response(WorkspaceSerializer(workspace, context=ctx).data, status=status.HTTP_200_OK)


@api_view(["GET"])
def member_list(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    members = Membership.objects.filter(workspace=membership.workspace).select_related("user")
    return Response(MemberSerializer(members.order_by("created_at"), many=True).data)
