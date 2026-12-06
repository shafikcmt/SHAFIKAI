from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("core.urls")),
    path("api/auth/", include("accounts.urls")),
    path("api/workspaces/", include("workspaces.urls")),
    path("api/workspaces/<uuid:ws>/", include("ai_gateway.urls")),
    path("api/workspaces/<uuid:ws>/", include("agents.urls")),
    path("api/workspaces/<uuid:ws>/", include("billing.workspace_urls")),
    path("api/workspaces/<uuid:ws>/", include("voice.urls")),
    path("api/billing/", include("billing.urls")),
    path("api/channels/", include("channels.urls")),
    path("api/desktop/", include("licenses.urls")),
    path("api/workspaces/<uuid:ws>/", include("licenses.workspace_urls")),
    path("api/workspaces/<uuid:ws>/", include("channels.workspace_urls")),
    path("api/workspaces/<uuid:ws>/conversations/", include("conversations.urls")),
]

# Dev-only endpoints are always routed but each view 404s unless DEBUG is on.
urlpatterns += [path("api/dev/", include("ai_gateway.dev_urls"))]
