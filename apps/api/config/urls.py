from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from ai_gateway.views import mock_completion
from core.views import health

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/workspaces/", include("workspaces.urls")),
    path("api/billing/", include("billing.urls")),
    path("api/platform/", include("platform_admin.urls")),
]

if settings.DEBUG:
    urlpatterns += [path("api/dev/mock-completion/", mock_completion, name="mock-completion")]
