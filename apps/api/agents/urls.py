from django.urls import path

from . import api

urlpatterns = [
    path("persona/", api.persona, name="persona"),
    path("approvals/", api.approval_list, name="approvals"),
    path("approvals/<uuid:approval_id>/approve/", api.approval_approve, name="approval-approve"),
    path("approvals/<uuid:approval_id>/reject/", api.approval_reject, name="approval-reject"),
]
