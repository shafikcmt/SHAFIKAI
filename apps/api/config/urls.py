from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from ai_gateway.views import mock_completion
from calendars.api import google_callback as calendar_callback
from core.views import health
from mail.api import google_callback, microsoft_callback

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/workspaces/", include("workspaces.urls")),
    path("api/billing/", include("billing.urls")),
    path("api/devices/", include("licenses.urls")),
    path("api/platform/", include("platform_admin.urls")),
    path("api/mail/google/callback/", google_callback, name="google-callback"),
    path("api/mail/microsoft/callback/", microsoft_callback, name="microsoft-callback"),
    path("api/calendar/google/callback/", calendar_callback, name="calendar-callback"),
]

if settings.DEBUG:
    urlpatterns += [path("api/dev/mock-completion/", mock_completion, name="mock-completion")]
