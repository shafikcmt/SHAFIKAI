from django.urls import include, path

from usage.api import usage_summary

from . import views

urlpatterns = [
    path("", views.workspace_list, name="workspace-list"),
    path("<uuid:workspace_id>/", views.workspace_detail, name="workspace-detail"),
    path("<uuid:workspace_id>/members/", views.member_list, name="workspace-members"),
    path("<uuid:workspace_id>/usage/", usage_summary, name="workspace-usage"),
    path("<uuid:workspace_id>/ai/", include("ai_gateway.urls")),
    path("<uuid:workspace_id>/conversations/", include("conversations.urls")),
    path("<uuid:workspace_id>/", include("agents.urls")),
    path("<uuid:workspace_id>/", include("memory.urls")),
    path("<uuid:workspace_id>/", include("tasks.urls")),
    path("<uuid:workspace_id>/", include("knowledge.urls")),
    path("<uuid:workspace_id>/", include("calendars.urls")),
    path("<uuid:workspace_id>/", include("voice.urls")),
    path("<uuid:workspace_id>/", include("skills.urls")),
    path("<uuid:workspace_id>/", include("billing.workspace_urls")),
    path("<uuid:workspace_id>/", include("mail.urls")),
    path("<uuid:workspace_id>/", include("licenses.workspace_urls")),
]
