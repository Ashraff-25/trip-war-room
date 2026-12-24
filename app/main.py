import math, secrets, time
from contextlib import asynccontextmanager
from datetime import date
from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from .auth import check_pw, current_user, decode, hash_pw, require, token
from .db import Base, Member, Session, Trip, User, Venue, VenueTag, engine, get_db
from .seed import seed

@asynccontextmanager
async def lifespan(_):
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    await seed()
    yield

app = FastAPI(title="AI Trip War Room", lifespan=lifespan)

class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
class Register(Login):
    displayName: str = Field(min_length=1, max_length=60)
class Refresh(BaseModel):
    refreshToken: str
class NewTrip(BaseModel):
    destination: str = Field(min_length=1, max_length=100)
    startDate: date
    endDate: date
    totalBudget: float = Field(gt=0, allow_inf_nan=False)
    maxParticipants: int = Field(ge=1, le=50)
    @model_validator(mode="after")
    def dates(self):
        if self.endDate < self.startDate: raise ValueError("endDate is before startDate")
        return self

def tokens(uid):
    return {"accessToken": token(uid, "access"), "refreshToken": token(uid, "refresh")}

@app.get("/health")
async def health(db=Depends(get_db)):
    await db.execute(select(1))
    return {"status": "ok"}

@app.post("/api/v1/auth/register", status_code=201)
async def register(b: Register, db=Depends(get_db)):
    u = User(email=b.email.lower(), password_hash=hash_pw(b.password), display_name=b.displayName)
    db.add(u)
    try: await db.commit()
    except IntegrityError: raise HTTPException(409, "Email already registered")
    return tokens(u.id)

@app.post("/api/v1/auth/login")
async def login(b: Login, db=Depends(get_db)):
    u = await db.scalar(select(User).where(User.email == b.email.lower()))
    if not u or not check_pw(b.password, u.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return tokens(u.id)

@app.post("/api/v1/auth/refresh")
async def refresh(b: Refresh):
    return tokens(decode(b.refreshToken, "refresh"))

@app.post("/api/v1/trips", status_code=201)
async def create_trip(b: NewTrip, u=Depends(require("planner", "leader", "admin")), db=Depends(get_db)):
    t = Trip(leader_user_id=u.id, destination=b.destination, start_date=b.startDate, end_date=b.endDate,
             total_budget=b.totalBudget, max_participants=b.maxParticipants,
             invite_code=secrets.token_urlsafe(8))
    db.add(t); await db.flush()
    db.add(Member(trip_id=t.id, user_id=u.id, role="leader")); await db.commit()
    return {"tripId": t.id, "inviteCode": t.invite_code, "status": t.status,
            "leaderUserId": u.id, "createdAt": t.created_at}

@app.post("/api/v1/trips/join/{code}")
async def join(code: str, u=Depends(current_user), db=Depends(get_db)):
    # Row lock only on joining (capacity), never on board edits
    t = await db.scalar(select(Trip).where(Trip.invite_code == code).with_for_update())
    if not t: raise HTTPException(404, "Invalid invite code")
    m = await db.get(Member, (t.id, u.id))
    if not m:
        n = await db.scalar(select(func.count()).select_from(Member).where(Member.trip_id == t.id))
        if n >= t.max_participants: raise HTTPException(409, "Room is full")
        m = Member(trip_id=t.id, user_id=u.id, role="viewer" if u.role == "viewer" else "planner")
        db.add(m); await db.commit()
    return {"tripId": t.id, "role": m.role}

def km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 12742 * math.asin(math.sqrt(h))

@app.get("/api/v1/destinations/{destination}/venues")
async def venues(destination: str, near: str | None = None, radiusKm: float = 2,
                 u=Depends(current_user), db=Depends(get_db)):
    point = None
    if near:
        try:
            point = [float(x) for x in near.split(",")]
            lat, lng = point
            if not (-90 <= lat <= 90 and -180 <= lng <= 180): raise ValueError
        except ValueError:
            raise HTTPException(422, "near must be 'lat,lng'")
    rows = (await db.scalars(select(Venue).where(Venue.destination == destination))).all()
    tags = (await db.scalars(select(VenueTag))).all()
    return {"destination": destination, "venues": [
        {"venueId": v.id, "name": v.name, "category": v.category, "pricePerPerson": v.price_per_person,
         "dietaryTags": [t.tag for t in tags if t.venue_id == v.id],
         "hours": {"open": v.hours_open.strftime("%H:%M"), "close": v.hours_close.strftime("%H:%M")},
         "coordinates": {"lat": v.lat, "lng": v.lng}, "description": v.description}
        for v in rows if not point or km(*point, v.lat, v.lng) <= radiusKm]}

@app.websocket("/ws/trips/{trip_id}")
async def gateway(ws: WebSocket, trip_id: int):
    await ws.accept()
    try:
        # Token goes in the first message so it never lands in URL logs
        uid = decode((await ws.receive_json())["token"], "access")
        async with Session() as db:
            if not await db.get(Member, (trip_id, uid)): raise ValueError
        await ws.send_json({"event": "trip.sync.ready", "tripId": trip_id, "payload": {}})
        while True:
            msg = await ws.receive_json()
            if msg.get("event") == "trip.sync.ping":
                await ws.send_json({"event": "trip.sync.pong", "tripId": trip_id,
                    "payload": {"serverReceivedAt": int(time.time()*1000)}})
    except WebSocketDisconnect:
        pass
    except (HTTPException, KeyError, TypeError, ValueError, AttributeError):
        await ws.close(code=1008)
