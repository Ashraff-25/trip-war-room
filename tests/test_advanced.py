from .test_week1 import TRIP, c, user

def test_refresh_rotates_and_logout_revokes(c):
    first = user(c)[0]["refreshToken"]
    use = lambda t: c.post("/api/v1/auth/refresh", json={"refreshToken": t})
    second = use(first).json()["refreshToken"]
    assert use(first).status_code == 401 and use(second).status_code == 401   # reuse ends all sessions
    t = user(c)[0]["refreshToken"]
    assert c.post("/api/v1/auth/logout", json={"refreshToken": t}).status_code == 204
    assert use(t).status_code == 401

def test_leader_controls_roles_and_presence(c):
    lt, lh = user(c)
    gt, gh = user(c)
    trip = c.post("/api/v1/trips", json=TRIP, headers=lh).json()
    base = f"/api/v1/trips/{trip['tripId']}/members"
    assert c.get(base, headers=gh).status_code == 403
    with c.websocket_connect(f"/ws/trips/{trip['tripId']}") as ws:
        ws.send_json({"token": lt["accessToken"]})
        ws.receive_json()
        c.post(f"/api/v1/trips/join/{trip['inviteCode']}", headers=gh)
        assert ws.receive_json()["event"] == "trip.members.changed"
    guest = c.get("/api/v1/me", headers=gh).json()["id"]
    assert c.patch(f"{base}/{guest}", json={"role": "viewer"}, headers=gh).status_code == 403
    assert c.patch(f"{base}/{guest}", json={"role": "viewer"}, headers=lh).status_code == 200
    assert [m["role"] for m in c.get(base, headers=gh).json()] == ["leader", "viewer"]
