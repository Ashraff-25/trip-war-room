"""Shared itinerary and expense splitting. Money is stored as integer cents."""
from datetime import date, time
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .auth import current_user
from .db import Expense, Member, Plan, Trip, get_db
from .rooms import notify

router = APIRouter(prefix="/api/v1/trips/{trip_id}")

def shares(cents, ids):
    base, extra = divmod(cents, len(ids))
    return {u: base + (n < extra) for n, u in enumerate(sorted(ids))}

def settle(balance):
    """Greedy payments that bring every balance to zero."""
    owe = [[u, -v] for u, v in balance.items() if v < 0]
    due = [[u, v] for u, v in balance.items() if v > 0]
    out = []
    while owe and due:
        amount = min(owe[0][1], due[0][1])
        out.append({"from": owe[0][0], "to": due[0][0], "cents": amount})
        for side in (owe, due):
            side[0][1] -= amount
            if not side[0][1]: side.pop(0)
    return out

async def member(db, trip_id, uid, write=False):
    m = await db.get(Member, (trip_id, uid))
    if not m or (write and m.role == "viewer"): raise HTTPException(403, "You do not have permission for this")
    return m

class PlanIn(BaseModel):
    day: date
    at: time
    title: str = Field(min_length=1, max_length=120)

class ExpenseIn(BaseModel):
    description: str = Field(min_length=1, max_length=120)
    amount: float = Field(gt=0, le=1_000_000)
    splitBetween: list[int] = Field(min_length=1)

async def save(db, row, trip_id):
    db.add(row); await db.commit()
    await notify(trip_id, "trip.data.changed")
    return {"id": row.id}

@router.post("/plans", status_code=201)
async def add_plan(trip_id: int, b: PlanIn, u=Depends(current_user), db=Depends(get_db)):
    await member(db, trip_id, u.id, True)
    trip = await db.get(Trip, trip_id)
    if not trip.start_date <= b.day <= trip.end_date: raise HTTPException(422, "Pick a day within the trip")
    return await save(db, Plan(trip_id=trip_id, user_id=u.id, day=b.day, at=b.at, title=b.title), trip_id)

@router.post("/expenses", status_code=201)
async def add_expense(trip_id: int, b: ExpenseIn, u=Depends(current_user), db=Depends(get_db)):
    await member(db, trip_id, u.id, True)
    ids = set((await db.scalars(select(Member.user_id).where(Member.trip_id == trip_id))).all())
    cents = round(b.amount * 100)
    if not set(b.splitBetween) <= ids or not cents: raise HTTPException(422, "Check the amount and who shares it")
    return await save(db, Expense(trip_id=trip_id, payer_id=u.id, description=b.description,
                                  amount_cents=cents, split_between=sorted(set(b.splitBetween))), trip_id)

@router.get("/plans")
async def plans(trip_id: int, u=Depends(current_user), db=Depends(get_db)):
    await member(db, trip_id, u.id)
    rows = await db.scalars(select(Plan).where(Plan.trip_id == trip_id).order_by(Plan.day, Plan.at))
    return [{"id": p.id, "day": p.day, "at": p.at.strftime("%H:%M"), "title": p.title, "userId": p.user_id} for p in rows]

@router.get("/expenses")
async def expenses(trip_id: int, u=Depends(current_user), db=Depends(get_db)):
    await member(db, trip_id, u.id)
    rows = (await db.scalars(select(Expense).where(Expense.trip_id == trip_id).order_by(Expense.id))).all()
    ids = (await db.scalars(select(Member.user_id).where(Member.trip_id == trip_id))).all()
    balance = dict.fromkeys(ids, 0)
    for e in rows:
        balance[e.payer_id] += e.amount_cents
        for uid, c in shares(e.amount_cents, e.split_between).items(): balance[uid] -= c
    return {"spentCents": sum(e.amount_cents for e in rows), "balances": balance, "settlements": settle(balance),
            "items": [{"id": e.id, "description": e.description, "cents": e.amount_cents,
                       "payerId": e.payer_id, "shared": len(e.split_between)} for e in rows]}

@router.delete("/{kind}/{item_id}", status_code=204)
async def remove(trip_id: int, kind: str, item_id: int, u=Depends(current_user), db=Depends(get_db)):
    m = await member(db, trip_id, u.id, True)
    model = {"plans": Plan, "expenses": Expense}.get(kind)
    row = model and await db.get(model, item_id)
    if not row or row.trip_id != trip_id: raise HTTPException(404, "Not found")
    owner = row.user_id if model is Plan else row.payer_id
    if owner != u.id and m.role != "leader": raise HTTPException(403, "Only the author or leader can delete this")
    await db.delete(row); await db.commit()
    await notify(trip_id, "trip.data.changed")
