from django.conf import settings


class CorsMiddleware:
    """Minimal CORS for the configured web origin only (credentials allowed)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin")
        if origin in settings.DESKTOP_ORIGINS and request.path.startswith("/api/desktop/"):
            return self._desktop(request, origin)
        if request.method == "OPTIONS" and origin == settings.WEB_ORIGIN:
            from django.http import HttpResponse

            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)
        if origin and origin == settings.WEB_ORIGIN:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Credentials"] = "true"
            response["Access-Control-Allow-Headers"] = "content-type, x-csrftoken"
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response["Vary"] = "Origin"
        return response

    def _desktop(self, request, origin):
        """The Tauri webview: bearer-token API only, no cookies/credentials."""
        if request.method == "OPTIONS":
            from django.http import HttpResponse

            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)
        response["Access-Control-Allow-Origin"] = origin
        response["Access-Control-Allow-Headers"] = "content-type, authorization"
        response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response["Vary"] = "Origin"
        return response
