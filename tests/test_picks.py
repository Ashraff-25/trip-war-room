from .test_week1 import TRIP, c, user

def test_members_save_picks_and_outsiders_cannot(c):
    h = user(c)[1]
    url = f"/api/v1/trips/{c.post('/api/v1/trips', json=TRIP, headers=h).json()['tripId']}/picks"
    for place in ("place-one", "place-two"):
        assert c.put(url, json={"kind": "hotel", "placeId": place}, headers=h).status_code == 200
    assert [p["placeId"] for p in c.get(url, headers=h).json()] == ["place-two"]
    assert c.get(url, headers=user(c)[1]).status_code == 403
