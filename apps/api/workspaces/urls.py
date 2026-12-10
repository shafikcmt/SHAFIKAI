from django.urls import path

from . import views

urlpatterns = [
    path("", views.workspace_list, name="workspace-list"),
    path("<uuid:workspace_id>/", views.workspace_detail, name="workspace-detail"),
    path("<uuid:workspace_id>/members/", views.member_list, name="workspace-members"),
]
