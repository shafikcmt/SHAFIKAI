from django.urls import path

from . import api

urlpatterns = [
    path("memory/", api.memory_list, name="memory"),
    path("memory/export/", api.memory_export, name="memory-export"),
    path("memory/<uuid:item_id>/", api.memory_detail, name="memory-detail"),
    path("notes/", api.note_list, name="notes"),
    path("notes/<uuid:note_id>/", api.note_detail, name="note-detail"),
]
