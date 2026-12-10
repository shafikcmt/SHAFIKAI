from django.urls import path

from . import api

urlpatterns = [
    path("models/", api.model_list, name="ai-models"),
    path("credentials/", api.credential_list, name="ai-credentials"),
    path("credentials/<uuid:credential_id>/", api.credential_detail, name="ai-credential"),
    path("credentials/<uuid:credential_id>/test/", api.credential_test, name="ai-credential-test"),
]
