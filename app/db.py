import os
from datetime import date, datetime, time
from sqlalchemy import JSON, CheckConstraint as Check, ForeignKey as FK, Index, func
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column as col
from sqlalchemy.pool import NullPool

engine = create_async_engine(os.environ["DATABASE_URL"].replace("postgres://", "postgresql://", 1).replace("postgresql://", "postgresql+asyncpg://", 1), poolclass=NullPool)
Session = async_sessionmaker(engine, expire_on_commit=False)

async def get_db():
    async with Session() as s:
        yield s

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = "users"
    __table_args__ = (Check("role in ('viewer','planner','leader','admin')"),)
    id: Mapped[int] = col(primary_key=True)
    email: Mapped[str] = col(unique=True)
    password_hash: Mapped[str]
    display_name: Mapped[str]
    role: Mapped[str] = col(default="planner")
    budget_ceiling: Mapped[float | None]

class Trip(Base):
    __tablename__ = "trips"
    id: Mapped[int] = col(primary_key=True)
    leader_user_id: Mapped[int] = col(FK("users.id"))
    destination: Mapped[str]
    start_date: Mapped[date]
    end_date: Mapped[date]
    total_budget: Mapped[float]
    max_participants: Mapped[int]
    invite_code: Mapped[str] = col(unique=True)
    status: Mapped[str] = col(default="drafting")
    created_at: Mapped[datetime] = col(server_default=func.now())

class Member(Base):
    __tablename__ = "trip_members"
    __table_args__ = (Check("role in ('viewer','planner','leader')"),)
    trip_id: Mapped[int] = col(FK("trips.id"), primary_key=True)
    user_id: Mapped[int] = col(FK("users.id"), primary_key=True)
    role: Mapped[str]

class Venue(Base):
    __tablename__ = "venue_metadata"
    __table_args__ = (Index("ix_venue_geo", "destination", "lat", "lng"),)
    id: Mapped[str] = col(primary_key=True)
    destination: Mapped[str]
    name: Mapped[str]
    category: Mapped[str]
    price_per_person: Mapped[float]
    hours_open: Mapped[time]
    hours_close: Mapped[time]
    lat: Mapped[float]
    lng: Mapped[float]
    description: Mapped[str]

class VenueTag(Base):
    __tablename__ = "venue_dietary_tags"
    venue_id: Mapped[str] = col(FK("venue_metadata.id"), primary_key=True)
    tag: Mapped[str] = col(primary_key=True)

class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    jti: Mapped[str] = col(primary_key=True)
    user_id: Mapped[int] = col(FK("users.id"), index=True)
    revoked: Mapped[bool] = col(default=False)

class ItineraryItem(Base):
    __tablename__ = "itinerary_items"
    __table_args__ = (Check("start_time < end_time"),)
    id: Mapped[int] = col(primary_key=True)
    trip_id: Mapped[int] = col(FK("trips.id"), index=True)
    venue_id: Mapped[str] = col(FK("venue_metadata.id"))
    day_index: Mapped[int]
    start_time: Mapped[time]
    end_time: Mapped[time]
    lifecycle_stage: Mapped[str] = col(default="drafting")
    position_version: Mapped[int] = col(default=1)

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = col(primary_key=True)
    trip_id: Mapped[int] = col(FK("trips.id"), index=True)
    user_id: Mapped[int] = col(FK("users.id"))
    body: Mapped[str]
    created_at: Mapped[datetime] = col(server_default=func.now())

class Interaction(Base):
    __tablename__ = "interactions"
    id: Mapped[int] = col(primary_key=True)
    user_id: Mapped[int] = col(FK("users.id"))
    trip_id: Mapped[int] = col(FK("trips.id"))
    venue_id: Mapped[str] = col(FK("venue_metadata.id"))
    liked: Mapped[bool]

class RoomType(Base):
    __tablename__ = "room_types"
    venue_id: Mapped[str] = col(FK("venue_metadata.id"), primary_key=True)
    name: Mapped[str] = col(primary_key=True)
    sleeps: Mapped[int]
    price_per_night: Mapped[float]

class Pick(Base):
    """A member's chosen hotel or restaurant. Only the Google place ID is stored."""
    __tablename__ = "trip_picks"
    trip_id: Mapped[int] = col(FK("trips.id"), primary_key=True)
    user_id: Mapped[int] = col(FK("users.id"), primary_key=True)
    kind: Mapped[str] = col(primary_key=True)
    place_id: Mapped[str]

class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[int] = col(primary_key=True)
    trip_id: Mapped[int] = col(FK("trips.id"), index=True)
    user_id: Mapped[int] = col(FK("users.id"))
    day: Mapped[date]
    at: Mapped[time]
    title: Mapped[str]

class Expense(Base):
    __tablename__ = "expenses"
    id: Mapped[int] = col(primary_key=True)
    trip_id: Mapped[int] = col(FK("trips.id"), index=True)
    payer_id: Mapped[int] = col(FK("users.id"))
    description: Mapped[str]
    amount_cents: Mapped[int]
    split_between: Mapped[list] = col(JSON)
