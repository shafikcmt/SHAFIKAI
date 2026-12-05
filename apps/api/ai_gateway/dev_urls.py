from django.urls import path

from .views import mock_completion

urlpatterns = [path("mock-completion/", mock_completion, name="mock-completion")]
