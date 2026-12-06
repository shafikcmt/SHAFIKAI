import pytest

from workspaces.models import Workspace

pytestmark = pytest.mark.django_db

ENDPOINTS = ["/api/workspaces/{id}/", "/api/workspaces/{id}/members/"]


def _login(api, user):
    api.force_authenticate(user)


def test_list_only_own_workspaces(api, alice, bob):
    _login(api, alice)
    data = api.get("/api/workspaces/").json()
    assert len(data) == 1 and data[0]["role"] == "owner"
    assert str(Workspace.objects.for_user(bob).get().id) != data[0]["id"]


@pytest.mark.parametrize("pattern", ENDPOINTS)
def test_cross_workspace_access_returns_404(api, alice, bob, pattern):
    bob_ws = Workspace.objects.for_user(bob).get()
    _login(api, alice)
    assert api.get(pattern.format(id=bob_ws.id)).status_code == 404


@pytest.mark.parametrize("pattern", ENDPOINTS)
def test_own_workspace_ok(api, alice, pattern):
    ws = Workspace.objects.for_user(alice).get()
    _login(api, alice)
    assert api.get(pattern.format(id=ws.id)).status_code == 200


@pytest.mark.parametrize("pattern", ENDPOINTS)
def test_anonymous_denied(api, alice, pattern):
    ws = Workspace.objects.for_user(alice).get()
    assert api.get(pattern.format(id=ws.id)).status_code in (401, 403)
