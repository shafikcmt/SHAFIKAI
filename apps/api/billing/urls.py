from django.urls import path

from . import views

urlpatterns = [
    path("plans/", views.plans),
    path("webhooks/<str:provider>/", views.webhook),
]
