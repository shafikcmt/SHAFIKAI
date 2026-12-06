from django.urls import path

from . import views

urlpatterns = [
    path("persona/", views.PersonaView.as_view()),
    path("memory/", views.MemoryListView.as_view()),
    path("memory/export/", views.MemoryExportView.as_view()),
    path("memory/<uuid:mid>/", views.MemoryDetailView.as_view()),
    path("memory/<uuid:mid>/accept/", views.MemoryAcceptView.as_view()),
    path("notes/", views.NoteListView.as_view()),
    path("reminders/", views.ReminderListView.as_view()),
    path("agent/runs/", views.RunCreateView.as_view()),
    path("agent/runs/<uuid:rid>/", views.RunDetailView.as_view()),
    path("approvals/", views.ApprovalListView.as_view()),
    path("approvals/<uuid:aid>/approve/", views.ApprovalDecisionView.as_view()),
    path("approvals/<uuid:aid>/reject/", views.RejectView.as_view()),
    path("digests/", views.DigestListView.as_view()),
]
