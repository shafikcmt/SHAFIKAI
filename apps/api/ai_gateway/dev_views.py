from django.conf import settings
from django.http import Http404
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .base import CompletionRequest
from .services import complete


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def mock_completion(request):
    if not settings.DEBUG:
        raise Http404
    prompt = str(request.data.get("prompt", ""))
    result = complete(CompletionRequest(model="mock-1", prompt=prompt), provider="mock")
    return Response(
        {
            "provider": result.provider,
            "model": result.model,
            "text": result.text,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
        }
    )
