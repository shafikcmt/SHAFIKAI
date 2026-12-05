from dataclasses import asdict

from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.response import Response

from .base import CompletionRequest
from .gateway import get_provider


@api_view(["POST"])
@authentication_classes([])
@permission_classes([])
def mock_completion(request):
    """Dev-only endpoint (routed only when DEBUG). Never calls a live provider."""
    prompt = request.data.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return Response({"error": "prompt is required"}, status=400)
    result = get_provider().complete(CompletionRequest(prompt=prompt))
    return Response(asdict(result))
