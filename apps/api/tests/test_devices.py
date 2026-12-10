from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from licenses.models import Device, DeviceActivation
from usage.models import Plan
from workspaces.models import Membership, Role, Workspace

pytestmark = pytest.mark.django_db


@pytest.fixture
def alice(make_user):
    return make_user(email="alice@example.com", name="Alice")


@pytest.fixture
def ws(alice) -> Workspace:
    return Workspace.objects.get(memberships__user=alice)


@pytest.fixture
def web(alice) -> APIClient:
    client = APIClient()
    client.force_authenticate(alice)
    return client


def start(app: APIClient, name="Office PC"):
    res = app.post("/api/devices/start/", {"name": name, "platform": "windows"}, format="json")
    assert res.status_code == 201, res.content
    return res.json()


def poll(app: APIClient, device_code: str):
    return app.post("/api/devices/token/", {"device_code": device_code}, format="json")


def sign_in(web: APIClient, ws: Workspace, name="Office PC") -> str:
    app = APIClient()
    flow = start(app, name)
    res = web.post(
        "/api/devices/activate/",
        {"code": flow["user_code"], "workspace_id": str(ws.id), "approve": True},
        format="json",
    )
    assert res.status_code == 200, res.content
    res = poll(app, flow["device_code"])
    assert res.status_code == 200, res.content
    return res.json()["access_token"]


def as_device(token: str) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Device {token}")
    return client


def test_device_flow_end_to_end(web, ws, alice) -> None:
    app = APIClient()
    flow = start(app)
    assert flow["verification_uri_complete"].endswith(f"/activate?code={flow['user_code']}")
    assert flow["interval"] == 5 and len(flow["user_code"]) == 9
    assert poll(app, flow["device_code"]).json()["error"] == "authorization_pending"
    assert poll(app, flow["device_code"]).json()["error"] == "slow_down"

    # The person sees what is asking before approving; lower-case input with spaces works.
    seen = web.get(f"/api/devices/activate/?code={flow['user_code'].lower().replace('-', ' ')}")
    assert seen.status_code == 200 and seen.json()["name"] == "Office PC"
    web.post(
        "/api/devices/activate/",
        {"code": flow["user_code"], "workspace_id": str(ws.id), "approve": True},
        format="json",
    )
    DeviceActivation.objects.update(last_polled_at=None)
    res = poll(app, flow["device_code"])
    assert res.status_code == 200
    token = res.json()["access_token"]
    assert token.startswith("sad_") and res.json()["workspace_id"] == str(ws.id)
    # Only a hash is stored, and the code cannot be used twice.
    device = Device.objects.get()
    assert token not in device.token_hash and device.user == alice
    assert poll(app, flow["device_code"]).json()["error"] == "invalid_grant"

    me = as_device(token).get("/api/auth/me/")
    assert me.status_code == 200 and me.json()["user"]["email"] == "alice@example.com"


def test_denied_and_expired_codes(web, ws) -> None:
    app = APIClient()
    flow = start(app)
    web.post(
        "/api/devices/activate/",
        {"code": flow["user_code"], "workspace_id": str(ws.id), "approve": False},
        format="json",
    )
    assert poll(app, flow["device_code"]).json()["error"] == "access_denied"

    late = start(app)
    DeviceActivation.objects.filter(user_code=late["user_code"]).update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )
    assert poll(app, late["device_code"]).json()["error"] == "expired_token"
    assert web.get(f"/api/devices/activate/?code={late['user_code']}").status_code == 404
    assert poll(app, "made-up").json()["error"] == "invalid_grant"
    assert not Device.objects.exists()


def test_device_token_only_reaches_allowed_routes_in_its_workspace(web, ws, make_user) -> None:
    device = as_device(sign_in(web, ws))
    base = f"/api/workspaces/{ws.id}"
    assert device.get(f"{base}/persona/").status_code == 200
    assert device.get(f"{base}/voice/").status_code == 200
    assert device.get(f"{base}/approvals/").status_code == 200
    res = device.post(f"{base}/conversations/", {"title": "From desktop"}, format="json")
    assert res.status_code == 201, res.content
    # Web-only areas are closed to the desktop token.
    assert device.patch(f"{base}/persona/", {"name": "X"}, format="json").status_code == 403
    assert device.get(f"{base}/mail/mailboxes/").status_code == 403
    assert device.get(f"{base}/devices/").status_code == 403
    assert device.get(f"{base}/members/").status_code == 403
    assert device.post("/api/auth/logout/").status_code in (401, 403)
    # Another workspace the same person belongs to is not reachable with this token.
    bob = make_user(email="bob@example.com", name="Bob")
    team = Workspace.objects.get(memberships__user=bob)
    Membership.objects.create(workspace=team, user=ws.memberships.first().user, role=Role.MEMBER)
    assert device.get(f"/api/workspaces/{team.id}/persona/").status_code == 404


def test_revoke_from_web_and_sign_out_from_device(web, ws) -> None:
    token = sign_in(web, ws)
    device = as_device(token)
    listed = web.get(f"/api/workspaces/{ws.id}/devices/").json()
    assert [d["name"] for d in listed] == ["Office PC"] and listed[0]["active"] is True
    web.post(f"/api/workspaces/{ws.id}/devices/{listed[0]['id']}/revoke/")
    assert device.get("/api/auth/me/").status_code == 401

    second = as_device(sign_in(web, ws, name="Laptop"))
    assert second.get("/api/devices/self/").json()["name"] == "Laptop"
    assert second.delete("/api/devices/self/").status_code == 204
    assert second.get("/api/devices/self/").status_code == 401
    # A browser session has no device to show.
    assert web.get("/api/devices/self/").status_code == 404


def test_plan_device_limit(web, ws) -> None:
    Plan.objects.filter(is_default=True).update(max_devices=1)
    sign_in(web, ws)
    app = APIClient()
    flow = start(app, "Second PC")
    res = web.post(
        "/api/devices/activate/",
        {"code": flow["user_code"], "workspace_id": str(ws.id), "approve": True},
        format="json",
    )
    assert res.status_code == 400 and res.json()["code"] == "device_limit"
    # Freeing a slot lets the next one in.
    Device.objects.update(revoked_at=timezone.now())
    sign_in(web, ws, name="Second PC")
    assert Device.objects.filter(revoked_at__isnull=True).count() == 1


def test_limit_rechecked_when_token_is_issued(web, ws) -> None:
    Plan.objects.filter(is_default=True).update(max_devices=1)
    app1, app2 = APIClient(), APIClient()
    one, two = start(app1, "PC 1"), start(app2, "PC 2")
    for flow in (one, two):
        web.post(
            "/api/devices/activate/",
            {"code": flow["user_code"], "workspace_id": str(ws.id), "approve": True},
            format="json",
        )
    assert poll(app1, one["device_code"]).status_code == 200
    assert poll(app2, two["device_code"]).json()["error"] == "device_limit"
    assert Device.objects.count() == 1


def test_cross_workspace_and_other_people(web, ws, make_user) -> None:
    token = sign_in(web, ws)
    bob = make_user(email="bob@example.com", name="Bob")
    bob_ws = Workspace.objects.get(memberships__user=bob)
    bob_web = APIClient()
    bob_web.force_authenticate(bob)
    own_id = web.get(f"/api/workspaces/{ws.id}/devices/").json()[0]["id"]
    # Bob cannot list or revoke Alice's devices, or approve into her workspace.
    assert bob_web.get(f"/api/workspaces/{ws.id}/devices/").status_code == 404
    assert bob_web.post(f"/api/workspaces/{ws.id}/devices/{own_id}/revoke/").status_code == 404
    assert bob_web.post(f"/api/workspaces/{bob_ws.id}/devices/{own_id}/revoke/").status_code == 404
    flow = start(APIClient())
    res = bob_web.post(
        "/api/devices/activate/",
        {"code": flow["user_code"], "workspace_id": str(ws.id), "approve": True},
        format="json",
    )
    assert res.status_code == 404
    assert as_device(token).get("/api/auth/me/").status_code == 200
    # Anonymous callers cannot approve.
    anon = APIClient().post(
        "/api/devices/activate/",
        {"code": flow["user_code"], "workspace_id": str(ws.id), "approve": True},
        format="json",
    )
    assert anon.status_code in (401, 403)


def test_bad_tokens_and_bad_input(ws) -> None:
    assert as_device("sad_wrong").get("/api/auth/me/").status_code == 401
    assert as_device("nope").get("/api/auth/me/").status_code == 401
    app = APIClient()
    assert app.post("/api/devices/start/", {"name": "", "platform": "windows"}).status_code == 400
    assert app.post("/api/devices/start/", {"name": "PC", "platform": "dos"}).status_code == 400
