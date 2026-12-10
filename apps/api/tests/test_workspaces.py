import uuid

import pytest
from rest_framework.test import APIClient

from audit.services import redact
from workspaces.models import Membership, Role, Workspace

pytestmark = pytest.mark.django_db


def test_list_only_my_workspaces(api: APIClient, make_user) -> None:
    alice = make_user(email="alice@example.com", name="Alice")
    make_user(email="bob@example.com", name="Bob")
    api.force_authenticate(alice)
    res = api.get("/api/workspaces/")
    assert res.status_code == 200
    names = [w["name"] for w in res.json()]
    assert names == ["Alice's workspace"]


def test_cross_workspace_access_returns_404(api: APIClient, make_user) -> None:
    alice = make_user(email="alice@example.com", name="Alice")
    bob = make_user(email="bob@example.com", name="Bob")
    bob_ws = Workspace.objects.get(memberships__user=bob)
    api.force_authenticate(alice)
    assert api.get(f"/api/workspaces/{bob_ws.id}/").status_code == 404
    assert api.get(f"/api/workspaces/{bob_ws.id}/members/").status_code == 404
    assert api.patch(f"/api/workspaces/{bob_ws.id}/", {"name": "x"}).status_code == 404
    assert api.get(f"/api/workspaces/{uuid.uuid4()}/").status_code == 404
    bob_ws.refresh_from_db()
    assert bob_ws.name == "Bob's workspace"


def test_owner_can_rename_viewer_cannot(api: APIClient, make_user) -> None:
    owner = make_user(email="owner@example.com", name="Owner")
    viewer = make_user(email="viewer@example.com", name="Viewer")
    ws = Workspace.objects.get(memberships__user=owner)
    Membership.objects.create(workspace=ws, user=viewer, role=Role.VIEWER)

    api.force_authenticate(viewer)
    assert api.get(f"/api/workspaces/{ws.id}/").json()["role"] == "viewer"
    assert api.patch(f"/api/workspaces/{ws.id}/", {"name": "Hacked"}).status_code == 403
    members = api.get(f"/api/workspaces/{ws.id}/members/").json()
    assert {m["email"] for m in members} == {"owner@example.com", "viewer@example.com"}

    api.force_authenticate(owner)
    res = api.patch(f"/api/workspaces/{ws.id}/", {"name": "Shafik Traders"}, format="json")
    assert res.status_code == 200
    assert res.json()["name"] == "Shafik Traders"


def test_anonymous_cannot_list_workspaces(api: APIClient) -> None:
    assert api.get("/api/workspaces/").status_code == 403


def test_redact_hides_secrets_recursively() -> None:
    payload = {"email": "a@b.c", "password": "x", "nested": {"api_key": "k", "ok": 1}}
    assert redact(payload) == {
        "email": "a@b.c",
        "password": "[redacted]",
        "nested": {"api_key": "[redacted]", "ok": 1},
    }
