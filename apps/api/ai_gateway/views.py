from rest_framework import serializers
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from .providers import CompletionRequest, Message
from .registry import get_provider


class MockCompletionSerializer(serializers.Serializer):
    prompt = serializers.CharField(max_length=4000)
    model = serializers.CharField(max_length=100, default="mock-small")


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def mock_completion(request: Request) -> Response:
    """DEBUG-only endpoint (wired in config/urls.py only when DEBUG is true)."""
    data = MockCompletionSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    result = get_provider("mock").complete(
        CompletionRequest(
            model=data.validated_data["model"],
            messages=(Message(role="user", content=data.validated_data["prompt"]),),
        )
    )
    return Response(
        {
            "provider": result.provider,
            "model": result.model,
            "content": result.content,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
        }
    )
