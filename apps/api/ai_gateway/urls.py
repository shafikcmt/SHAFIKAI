from django.urls import path

from . import views

urlpatterns = [
    path("models/", views.ModelsView.as_view()),
    path("usage/", views.UsageView.as_view()),
    path("credentials/", views.CredentialListView.as_view()),
    path("credentials/<str:provider>/", views.CredentialDetailView.as_view()),
    path("credentials/<str:provider>/test/", views.CredentialTestView.as_view()),
]
