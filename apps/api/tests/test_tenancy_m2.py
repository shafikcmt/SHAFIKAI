import pytest

from conversations.models import Conversation
from workspaces.models import Workspace

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(api, alice, bob):
    bob_ws = Workspace.objects.for_user(bob).get()
    conv = Conversation.objects.create(workspace=bob_ws, created_by=bob)
    api.force_authenticate(alice)
    return bob_ws, conv


def test_cross_workspace_endpoints_404(api, setup):
    bob_ws, conv = setup
    base = f"/api/workspaces/{bob_ws.id}/"
    checks = [
        ("get", "conversations/", None),
        ("post", "conversations/", {}),
        ("get", f"conversations/{conv.id}/", None),
        ("delete", f"conversations/{conv.id}/", None),
        ("post", f"conversations/{conv.id}/messages/", {"content": "hi"}),
        ("get", "models/", None),
        ("get", "usage/", None),
        ("get", "credentials/", None),
        ("post", "credentials/", {"provider": "openai", "api_key": "sk-test-12345678"}),
        ("delete", "credentials/openai/", None),
        ("post", "credentials/openai/test/", None),
    ]
    for method, path, body in checks:
        r = getattr(api, method)(base + path, *([body] if body is not None else []))
        assert r.status_code == 404, (method, path, r.status_code)
    assert Conversation.objects.count() == 1


def test_conversation_id_from_other_workspace_in_own_url_404(api, alice, setup):
    _, conv = setup
    own = Workspace.objects.for_user(alice).get()
    assert api.get(f"/api/workspaces/{own.id}/conversations/{conv.id}/").status_code == 404
