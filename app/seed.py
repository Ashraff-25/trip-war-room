import json
from datetime import time
from pathlib import Path
from .db import RoomType, Session, Venue, VenueTag

async def seed():
    rows = json.loads((Path(__file__).parent.parent / "data/lisbon.json").read_text())
    async with Session() as db:
        for vid, name, cat, price, tags, op, cl, lat, lng in rows:
            await db.merge(Venue(id=vid, destination="Lisbon, Portugal", name=name, category=cat,
                price_per_person=price, hours_open=time.fromisoformat(op), hours_close=time.fromisoformat(cl),
                lat=lat, lng=lng, description=f"Fictional {cat} venue in Lisbon: {name}."))
            await db.flush()
            for t in tags:
                await db.merge(VenueTag(venue_id=vid, tag=t))
        for v in [r for r in rows if r[1:] and r[2] == "lodging"]:
            for name, sleeps, factor in (("Standard double", 2, 1.6), ("Twin room", 2, 1.7), ("Family suite", 4, 2.9)):
                await db.merge(RoomType(venue_id=v[0], name=name, sleeps=sleeps, price_per_night=round(v[3] * factor)))
        await db.commit()
