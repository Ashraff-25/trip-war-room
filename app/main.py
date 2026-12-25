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
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from . import rooms
from .db import RefreshToken
import jwt
from sqlalchemy import update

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
        if self.startDate < date.today(): raise ValueError("startDate is in the past")
        if self.endDate < self.startDate: raise ValueError("endDate is before startDate")
        return self

app.include_router(rooms.router)
from . import planning
app.include_router(planning.router)

def jti(t):
    return jwt.decode(t, options={"verify_signature": False})["jti"]   # call only on verified or new tokens

async def tokens(db, uid):
    refresh = token(uid, "refresh")
    db.add(RefreshToken(jti=jti(refresh), user_id=uid)); await db.commit()
    return {"accessToken": token(uid, "access"), "refreshToken": refresh}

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
    return await tokens(db, u.id)

@app.post("/api/v1/auth/login")
async def login(b: Login, db=Depends(get_db)):
    u = await db.scalar(select(User).where(User.email == b.email.lower()))
    if not u or not check_pw(b.password, u.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return await tokens(db, u.id)

@app.post("/api/v1/auth/refresh")
async def refresh(b: Refresh, db=Depends(get_db)):
    uid = decode(b.refreshToken, "refresh")
    used = await db.execute(update(RefreshToken).where(RefreshToken.jti == jti(b.refreshToken),
                            RefreshToken.revoked.is_(False)).values(revoked=True))
    if used.rowcount != 1:      # reuse of an old token: end every session for this user
        await db.execute(update(RefreshToken).where(RefreshToken.user_id == uid).values(revoked=True))
        await db.commit()
        raise HTTPException(401, "Refresh token is no longer valid")
    return await tokens(db, uid)

@app.post("/api/v1/auth/logout", status_code=204)
async def logout(b: Refresh, db=Depends(get_db)):
    decode(b.refreshToken, "refresh")
    await db.execute(update(RefreshToken).where(RefreshToken.jti == jti(b.refreshToken)).values(revoked=True))
    await db.commit()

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
        await rooms.notify(t.id, "trip.members.changed")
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

# In production the built React app is served by this same server
dist = Path(__file__).parent.parent / "client/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True))
