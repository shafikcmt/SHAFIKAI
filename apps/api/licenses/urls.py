from django.urls import path

from . import views

urlpatterns = [
    path("authorize/", views.AuthorizeView.as_view()),
    path("token/", views.TokenView.as_view()),
    path("me/", views.MeView.as_view()),
    path("logout/", views.LogoutView.as_view()),
    path("chat/", views.ChatView.as_view()),
    path("transcribe/", views.TranscribeDesktopView.as_view()),
    path("approvals/", views.DeviceApprovalListView.as_view()),
    path("approvals/<uuid:aid>/approve/", views.DeviceApproveView.as_view()),
    path("approvals/<uuid:aid>/reject/", views.DeviceRejectView.as_view()),
    path("approvals/<uuid:aid>/result/", views.DeviceResultView.as_view()),
]
