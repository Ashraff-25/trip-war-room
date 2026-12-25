from app.planning import settle, shares
from .test_week1 import TRIP, c, user

def test_split_math():
    assert shares(1000, [3, 1, 2]) == {1: 334, 2: 333, 3: 333}
    assert settle({1: 667, 2: -333, 3: -334}) == [{"from": 2, "to": 1, "cents": 333}, {"from": 3, "to": 1, "cents": 334}]

def test_itinerary_and_expenses(c):
    lh, gh = user(c)[1], user(c)[1]
    trip = c.post("/api/v1/trips", json=TRIP, headers=lh).json()
    c.post(f"/api/v1/trips/join/{trip['inviteCode']}", headers=gh)
    base = f"/api/v1/trips/{trip['tripId']}"
    ids = [m["userId"] for m in c.get(base + "/members", headers=lh).json()]
    plan = {"day": TRIP["startDate"], "at": "10:00", "title": "Tram ride"}
    assert c.post(base + "/plans", json=plan, headers=gh).status_code == 201
    assert c.post(base + "/plans", json={**plan, "day": "2030-01-01"}, headers=gh).status_code == 422
    assert c.get(base + "/plans", headers=user(c)[1]).status_code == 403
    e = c.post(base + "/expenses", json={"description": "Dinner", "amount": 30, "splitBetween": ids}, headers=lh).json()
    data = c.get(base + "/expenses", headers=gh).json()
    assert data["spentCents"] == 3000 and data["settlements"][0]["cents"] == 1500
    assert c.delete(f"{base}/expenses/{e['id']}", headers=gh).status_code == 403
    assert c.delete(f"{base}/expenses/{e['id']}", headers=lh).status_code == 204
