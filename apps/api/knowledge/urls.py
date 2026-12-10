from django.urls import path

from . import api

urlpatterns = [
    path("knowledge/", api.document_list, name="knowledge"),
    path("knowledge/<uuid:document_id>/", api.document_detail, name="knowledge-detail"),
]
