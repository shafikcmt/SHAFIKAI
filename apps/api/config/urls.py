from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("core.urls")),
    path("api/auth/", include("accounts.urls")),
    path("api/workspaces/", include("workspaces.urls")),
]

# Dev-only endpoints are always routed but each view 404s unless DEBUG is on.
urlpatterns += [path("api/dev/", include("ai_gateway.dev_urls"))]
