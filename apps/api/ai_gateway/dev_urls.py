from django.urls import path

from . import dev_views

urlpatterns = [path("mock-completion/", dev_views.mock_completion)]
