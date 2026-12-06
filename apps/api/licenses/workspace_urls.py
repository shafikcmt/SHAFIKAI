from django.urls import path

from . import views

urlpatterns = [
    path("devices/", views.DeviceListView.as_view()),
    path("devices/<uuid:did>/", views.DeviceDetailView.as_view()),
]
