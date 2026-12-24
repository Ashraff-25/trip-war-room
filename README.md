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

## Still to do
Itinerary, chat and interaction tables; refresh-token revocation; board events (Week 2).
All venues are fictional.
