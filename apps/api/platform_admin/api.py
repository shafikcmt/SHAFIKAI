from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from audit.services import record

from . import services


@api_view(["GET"])
def overview(request: Request) -> Response:
    # 404 rather than 403, so the endpoint is not confirmed to non-staff.
    if not request.user.is_staff:
        raise NotFound()
    query = str(request.query_params.get("q", ""))[:100]
    record("platform_admin.overview.viewed", request=request)
    return Response(services.overview(query=query))
