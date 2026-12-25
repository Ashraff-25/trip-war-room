import uuid
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from sqlalchemy import update
from app.main import app
from app.db import Session, User

TRIP = {"destination": "Lisbon, Portugal", "startDate": "2027-01-10", "endDate": "2027-01-14",
        "totalBudget": 1200, "maxParticipants": 2}

@pytest.fixture(scope="module")
def c():
    with TestClient(app) as client: yield client

def user(c, role=None):
    email = f"{uuid.uuid4().hex}@example.com"
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "password123", "displayName": "T"})
    assert r.status_code == 201
    if role:
        async def set_role():
            async with Session() as db:
                await db.execute(update(User).where(User.email == email).values(role=role)); await db.commit()
        c.portal.call(set_role)
    t = r.json()
    return t, {"Authorization": f"Bearer {t['accessToken']}"}

def test_auth_and_refresh(c):
    t, _ = user(c)
    assert c.post("/api/v1/auth/refresh", json={"refreshToken": t["refreshToken"]}).status_code == 200
    assert c.post("/api/v1/auth/refresh", json={"refreshToken": t["accessToken"]}).status_code == 401

@pytest.mark.parametrize("role,code", [("viewer",403),("planner",201),("leader",201),("admin",201)])
def test_roles(c, role, code):
    assert c.post("/api/v1/trips", json=TRIP, headers=user(c, role)[1]).status_code == code

def test_join_capacity_and_socket(c):
    lt, lh = user(c)
    trip = c.post("/api/v1/trips", json=TRIP, headers=lh).json()
    url = f"/api/v1/trips/join/{trip['inviteCode']}"
    assert c.post(url, headers=user(c)[1]).json()["role"] == "planner"
    ot, oh = user(c)
    assert c.post(url, headers=oh).status_code == 409
    with c.websocket_connect(f"/ws/trips/{trip['tripId']}") as ws:
        ws.send_json({"token": lt["accessToken"]})
        assert ws.receive_json()["event"] == "trip.sync.ready"
        ws.send_json({"event": "trip.sync.ping"})
        assert ws.receive_json()["event"] == "trip.sync.pong"
    with c.websocket_connect(f"/ws/trips/{trip['tripId']}") as ws:
        ws.send_json({"token": ot["accessToken"]})
        with pytest.raises(WebSocketDisconnect): ws.receive_json()

def test_venues(c):
    url = "/api/v1/destinations/Lisbon, Portugal/venues"
    h = user(c)[1]
    assert len(c.get(url, headers=h).json()["venues"]) == 27
    near = c.get(url + "?near=38.7128,-9.1335", headers=h).json()["venues"]
    assert "v7" not in [v["venueId"] for v in near]
    assert c.get(url + "?near=abc", headers=h).status_code == 422
