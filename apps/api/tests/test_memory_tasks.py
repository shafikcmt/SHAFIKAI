import pytest

from memory import services as memory
from memory.models import MemoryItem
from tasks.models import Digest
from tasks.tasks import send_daily_digests
from workspaces.models import Membership, Workspace

pytestmark = pytest.mark.django_db


@pytest.fixture
def ws(alice, api):
    api.force_authenticate(alice)
    return Workspace.objects.for_user(alice).get()


def test_memory_crud_export_and_semantic_order(api, ws):
    base = f"/api/workspaces/{ws.id}/memory/"
    a = api.post(base, {"content": "my favourite fruit is mango"}).json()
    api.post(base, {"content": "the wifi password is on the fridge"})
    top = memory.search(ws, "which fruit is my favourite", k=1)[0]
    assert top.content == "my favourite fruit is mango"
    assert (
        api.patch(f"{base}{a['id']}/", {"content": "I like papaya"}, format="json").status_code
        == 200
    )
    assert memory.search(ws, "papaya", k=1)[0].content == "I like papaya"
    exported = api.get(base + "export/").json()["memories"]
    assert len(exported) == 2
    assert api.delete(f"{base}{a['id']}/").status_code == 204
    assert MemoryItem.objects.count() == 1


def test_no_memory_leak_across_workspaces(api, alice, bob):
    ws_a = Workspace.objects.for_user(alice).get()
    ws_b = Workspace.objects.for_user(bob).get()
    memory.add_memory(ws_b, "bob secret: the vault code is 1234")
    assert memory.search(ws_a, "vault code secret", k=5) == []
    api.force_authenticate(alice)
    run = api.post(
        f"/api/workspaces/{ws_a.id}/agent/runs/", {"content": "recall vault code"}
    ).json()
    assert "1234" not in run["reply"]
    item = MemoryItem.objects.get()
    assert api.get(f"/api/workspaces/{ws_a.id}/memory/").json() == []
    assert (
        api.patch(f"/api/workspaces/{ws_a.id}/memory/{item.id}/", {"content": "x"}).status_code
        == 404
    )
    assert api.delete(f"/api/workspaces/{ws_a.id}/memory/{item.id}/").status_code == 404
    assert api.post(f"/api/workspaces/{ws_a.id}/memory/{item.id}/accept/").status_code == 404


def test_cross_workspace_agent_endpoints_404(api, alice, bob):
    ws_b = Workspace.objects.for_user(bob).get()
    api.force_authenticate(bob)
    run = api.post(f"/api/workspaces/{ws_b.id}/agent/runs/", {"content": "remind me to z"}).json()
    appr = run["approvals"][0]["id"]
    api.force_authenticate(alice)
    base = f"/api/workspaces/{ws_b.id}/"
    for method, path in [
        ("get", "persona/"),
        ("put", "persona/"),
        ("get", "memory/"),
        ("post", "memory/"),
        ("get", "memory/export/"),
        ("get", "notes/"),
        ("get", "reminders/"),
        ("post", "agent/runs/"),
        ("get", f"agent/runs/{run['id']}/"),
        ("get", "approvals/"),
        ("post", f"approvals/{appr}/approve/"),
        ("post", f"approvals/{appr}/reject/"),
        ("get", "digests/"),
        ("post", "digests/"),
    ]:
        r = getattr(api, method)(base + path, {"content": "x"} if method != "get" else None)
        assert r.status_code == 404, (method, path, r.status_code)
    own = Workspace.objects.for_user(alice).get()
    # an approval id from another workspace is also 404 via my own workspace URL
    assert api.post(f"/api/workspaces/{own.id}/approvals/{appr}/approve/").status_code == 404
    assert api.get(f"/api/workspaces/{own.id}/agent/runs/{run['id']}/").status_code == 404


def test_viewer_cannot_use_write_endpoints(api, ws, bob):
    Membership.objects.create(workspace=ws, user=bob, role="viewer")
    api.force_authenticate(bob)
    base = f"/api/workspaces/{ws.id}/"
    assert api.get(base + "memory/").status_code == 200
    assert api.post(base + "memory/", {"content": "x"}).status_code == 403
    assert api.post(base + "agent/runs/", {"content": "x"}).status_code == 403
    assert (
        api.put(base + "persona/", {"name": "n", "language": "en"}, format="json").status_code
        == 403
    )


def test_digest_job_respects_toggle(api, ws):
    base = f"/api/workspaces/{ws.id}/"
    assert send_daily_digests() == 0
    api.put(
        base + "persona/", {"name": "Nora", "language": "bn", "digest_enabled": True}, format="json"
    )
    api.post(f"{base}agent/runs/", {"content": "x"})
    assert send_daily_digests() == 1
    d = Digest.objects.get()
    assert d.content.startswith("শুভ সকাল") and "Nora" in d.content
    api.put(
        base + "persona/",
        {"name": "Nora", "language": "bn", "digest_enabled": False},
        format="json",
    )
    assert send_daily_digests() == 0
    assert api.post(base + "digests/").status_code == 201
    assert len(api.get(base + "digests/").json()) == 2
