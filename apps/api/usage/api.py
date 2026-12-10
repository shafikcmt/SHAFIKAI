from dataclasses import asdict

from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from workspaces.permissions import require_membership

from . import services


@api_view(["GET"])
def usage_summary(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    return Response(asdict(services.summary(membership.workspace)))
