# AI Trip War Room (Week 1)
Track A (full stack), Option C: FastAPI, PostgreSQL, React.

## Run
1. Create a PostgreSQL database and user.
2. `cp .env.example .env`, fill it in, then `set -a; . ./.env; set +a`
3. `pip install -r requirements.txt`
4. `uvicorn app.main:app --reload` (tables and seed data are created on start; API docs at /docs)
5. `cd client && npm install && npm run dev`
6. Tests (use a throwaway database, they write to it): `python -m pytest`

## Decisions and deviations
- `users.role` is the account role; `trip_members.role` is the per-room role (added table).
- Sign-up always creates a planner. Make an admin with `UPDATE users SET role='admin' WHERE email='...';`
- WebSocket auth: first message is `{"token": "<access token>"}`.
- IDs are integers, not the `tr_` / `u_` strings in the PRD examples.

## Features
React client (sign in, trips, invite codes, venue filters, live presence, leader role control),
rotating refresh tokens with reuse detection and logout, 24 fictional Lisbon venues, CI tests.

New endpoints under `/api/v1`: `GET /me`, `GET /trips`, `GET /trips/{id}/members`,
`PATCH /trips/{id}/members/{userId}`, `POST /auth/logout`. Full reference at `/docs`.

## Data model
```mermaid
erDiagram
  users ||--o{ trip_members : joins
  trips ||--o{ trip_members : has
  users ||--o{ refresh_tokens : holds
  trips ||--o{ itinerary_items : schedules
  venue_metadata ||--o{ itinerary_items : used_in
  venue_metadata ||--o{ venue_dietary_tags : tagged
  trips ||--o{ chat_messages : contains
  users ||--o{ interactions : records
```

## Not yet built (Week 2 onward)
Board editing, chat and AI Concierge. Those tables exist but are unused. Run one server process.

## Map
Put `VITE_GOOGLE_MAPS_API_KEY=your-key` in `client/.env.local` (never commit it). Enable Maps JavaScript API and
Places API (New). The map shows nearby restaurants, hotels and guest rooms; it does not show availability or booking.
