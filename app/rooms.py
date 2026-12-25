"""Room endpoints and the presence gateway (single server process)."""
import asyncio
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import select
from .auth import current_user, decode
from .db import Pick, Member, RoomType, Session, Trip, User, get_db

router = APIRouter()
rooms: dict[int, dict[WebSocket, int]] = {}

async def notify(trip_id, event, skip=None):
    room = rooms.get(trip_id, {})
    msg = {"event": event, "tripId": trip_id, "payload": {"online": sorted(set(room.values()))}}
    for ws in list(room):
        if ws is not skip:
            try: await asyncio.wait_for(ws.send_json(msg), 1)
            except Exception: room.pop(ws, None)

@router.get("/api/v1/me")
async def me(u=Depends(current_user)):
    return {"id": u.id, "email": u.email, "displayName": u.display_name, "role": u.role}

@router.get("/api/v1/trips")
async def my_trips(u=Depends(current_user), db=Depends(get_db)):
    rows = await db.execute(select(Trip, Member.role).join(Member).where(Member.user_id == u.id).order_by(Trip.id.desc()))
    return [{"tripId": t.id, "destination": t.destination, "startDate": t.start_date, "endDate": t.end_date,
             "totalBudget": t.total_budget, "maxParticipants": t.max_participants,
             "inviteCode": t.invite_code, "myRole": r} for t, r in rows]

@router.get("/api/v1/trips/{trip_id}/members")
async def members(trip_id: int, u=Depends(current_user), db=Depends(get_db)):
    if not await db.get(Member, (trip_id, u.id)): raise HTTPException(403, "Not a member of this trip")
    rows = await db.execute(select(User, Member.role).join(Member, Member.user_id == User.id)
                            .where(Member.trip_id == trip_id).order_by(User.id))
    return [{"userId": x.id, "displayName": x.display_name, "role": r} for x, r in rows]

@router.get("/api/v1/venues/{venue_id}/rooms")
async def room_types(venue_id: str, u=Depends(current_user), db=Depends(get_db)):
    rows = await db.scalars(select(RoomType).where(RoomType.venue_id == venue_id).order_by(RoomType.price_per_night))
    return [{"name": x.name, "sleeps": x.sleeps, "pricePerNight": x.price_per_night} for x in rows]

class PickIn(BaseModel):
    kind: Literal["hotel", "restaurant", "room"]
    placeId: str = Field(min_length=5, max_length=300)

@router.put("/api/v1/trips/{trip_id}/picks")
async def save_pick(trip_id: int, b: PickIn, u=Depends(current_user), db=Depends(get_db)):
    m = await db.get(Member, (trip_id, u.id))
    if not m or m.role == "viewer": raise HTTPException(403, "Viewers and non-members cannot choose places")
    await db.merge(Pick(trip_id=trip_id, user_id=u.id, kind=b.kind, place_id=b.placeId))
    await db.commit()
    await notify(trip_id, "trip.picks.changed")
    return b

@router.get("/api/v1/trips/{trip_id}/picks")
async def picks(trip_id: int, u=Depends(current_user), db=Depends(get_db)):
    if not await db.get(Member, (trip_id, u.id)): raise HTTPException(403, "Not a member of this trip")
    rows = await db.execute(select(Pick, User.display_name).join(User, User.id == Pick.user_id).where(Pick.trip_id == trip_id))
    return [{"kind": p.kind, "placeId": p.place_id, "userId": p.user_id, "displayName": n} for p, n in rows]

class Role(BaseModel):
    role: Literal["viewer", "planner"]

@router.patch("/api/v1/trips/{trip_id}/members/{user_id}")
async def set_role(trip_id: int, user_id: int, b: Role, u=Depends(current_user), db=Depends(get_db)):
    mine = await db.get(Member, (trip_id, u.id))
    if not mine or mine.role != "leader": raise HTTPException(403, "Only the trip leader can change roles")
    target = await db.get(Member, (trip_id, user_id))
    if not target: raise HTTPException(404, "Member not found")
    if target.role == "leader": raise HTTPException(409, "The leader's role cannot be changed")
    target.role = b.role
    await db.commit()
    await notify(trip_id, "trip.members.changed")
    return {"userId": user_id, "role": b.role}

@router.websocket("/ws/trips/{trip_id}")
async def gateway(ws: WebSocket, trip_id: int):
    await ws.accept()
    try:
        uid = decode((await asyncio.wait_for(ws.receive_json(), 10))["token"], "access")
        async with Session() as db:
            if not await db.get(Member, (trip_id, uid)): raise ValueError
        room = rooms.setdefault(trip_id, {})
        room[ws] = uid
        await ws.send_json({"event": "trip.sync.ready", "tripId": trip_id,
                            "payload": {"online": sorted(set(room.values()))}})
        await notify(trip_id, "trip.presence.update", skip=ws)
        while True:
            if (await ws.receive_json()).get("event") == "trip.sync.ping":
                await ws.send_json({"event": "trip.sync.pong", "tripId": trip_id, "payload": {}})
    except WebSocketDisconnect:
        pass
    except (HTTPException, KeyError, TypeError, ValueError, AttributeError, asyncio.TimeoutError):
        await ws.close(code=1008)
    finally:
        if rooms.get(trip_id, {}).pop(ws, None):
            await notify(trip_id, "trip.presence.update")
