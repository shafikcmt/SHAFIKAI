"""URLconf that mimics DEBUG=True routing, to test the dev-only endpoint."""

from django.urls import include, path

urlpatterns = [
    path("api/", include("core.urls")),
    path("api/dev/", include("ai_gateway.dev_urls")),
]
