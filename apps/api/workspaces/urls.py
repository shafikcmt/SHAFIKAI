from django.urls import path

from . import views

urlpatterns = [
    path("", views.WorkspaceList.as_view()),
    path("<uuid:pk>/", views.WorkspaceDetail.as_view()),
    path("<uuid:pk>/members/", views.MemberList.as_view()),
]
