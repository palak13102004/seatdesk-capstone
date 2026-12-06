# SeatDesk

A local demonstration bus booking desk built with FastAPI, SQLAlchemy, SQLite, and plain HTML/CSS/JavaScript. The supplied data and assistant are deterministic and run offline.

## Run

Open this saved folder in VS Code, then open **Terminal → New Terminal**. Python 3.11 or newer is required; this computer has Python 3.14, which is new enough. First check it with `py --version`. These commands are for Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python load_seed.py
uvicorn main:app --port 8000
```

Keep the API terminal open. Open a second VS Code terminal for the browser page:

```powershell
python -m http.server 5500 --directory web
```

Open `http://localhost:5500` in a browser. The API documentation is at `http://127.0.0.1:8000/docs`. To stop either server, focus its terminal and press `Ctrl+C`. To save edits in VS Code, press `Ctrl+S`; the project files are in this repository folder.

## Configuration

Copy `.env.example` to `.env` before running the API. `DATABASE_URL` defaults to a local SQLite file named `seatdesk.db`; `JWT_SECRET` and `JWT_EXPIRE_MINUTES` configure login tokens; `LLM_MODE=mock` selects the offline trip parser; `GEMINI_API_KEY` is blank and unused in mock mode. The development JWT secret in `.env.example` is only for local learning. The `.env`, database files, notification log, Python cache, and virtual environment are ignored by Git.

For a hosted PostgreSQL database, set `DATABASE_URL` to its SQLAlchemy URL and install the matching PostgreSQL driver. Because the seed inserts explicit IDs, set each serial sequence to its table's maximum ID after loading; for example: `SELECT setval(pg_get_serial_sequence('users', 'id'), (SELECT MAX(id) FROM users));` Repeat with each table name. Hosted LLM mode is optional and is not needed for the project checkpoints; mock mode is the supported default.

## Endpoints

| Method and path | Role | Success | Main failures |
| --- | --- | --- | --- |
| `GET /health` | Anyone | 200 | — |
| `POST /auth/register` | Anyone | 201 | 400 duplicate email; 422 invalid/missing fields or password length |
| `POST /auth/login` | Anyone | 200 | 401 wrong email or password |
| `GET /auth/me` | Signed-in user | 200 | 401 missing, invalid, or expired token |
| `GET /trips` | Anyone | 200 page | 422 invalid query |
| `GET /trips/{trip_id}` | Anyone | 200 trip | 404 unknown trip |
| `POST /bookings` | Passenger | 201 booking | 401, 403, 404, 400, 422 |
| `GET /bookings` | Passenger (own) or operator (all) | 200 page | 401; 403 conductor |
| `POST /bookings/{booking_id}/pay` | Owning passenger | 200 confirmed booking | 401, 403, 404, 400 |
| `PATCH /bookings/{booking_id}/status` | Operator or conductor | 200 booking | 401, 403, 404, 400, 422 |
| `POST /bookings/{booking_id}/cancel` | Owning passenger | 200 cancellation | 401, 403, 404, 400 |
| `GET /operator/summary` | Operator | 200 summary | 401, 403 |
| `POST /operator/release-stale-holds` | Operator | 200 released IDs | 401, 403 |
| `GET /routes/{route_id}/timetable` | Anyone | 200 merged trips | 404 unknown route; 422 missing operator |
| `POST /ai/search` | Anyone | 200 parsed search | 422 invalid body; 502 empty/invalid model reply |
| `GET /advisories/search` | Anyone | 200 ranked advisories | 422 invalid query |

All errors use the JSON `detail` field. Database responses use response models so password hashes stay on the server. Booking and refund time rules use the fixed `DESK_NOW` value in the supplied seed file.

## Algorithms

| Function | Complexity | Notes |
| --- | --- | --- |
| `merge_sorted` | O(n + m) | Two pointers; ties prefer the first list. |
| `second_highest_fare` | O(n) | Single pass over distinct largest values. |
| `duplicate_bookings` | O(n + k log k) | Count pairs, then sort duplicate pairs. |
| `pairs_for_budget_nested` | O(n²) | Checks each index pair once; 1,225 comparisons for 50 fares. |
| `pairs_for_budget_hashed` | O(n + r log r) | Stores prior indices by fare; 50 lookups for 50 fares. |

Dictionary lookup checks a key directly through its hash rather than scanning every fare, so the lookup count grows once per input item instead of once per pair.

## Verification log

### Part A — Seed and SQL reports

The loader printed: loaded: users=20 routes=10 trips=50 bookings=110 ledger=102. R1–R5 were run against the isolated fresh-seed SQLite database in the Codex work folder; the project database was not changed.

- R1, non-cancelled booking totals by route: Bengaluru–Chennai 6 bookings / 24 seats / INR 16,440; Chennai–Bengaluru 9 / 21 / INR 12,230; Bengaluru–Hyderabad 11 / 27 / INR 33,070; Hyderabad–Bengaluru 7 / 21 / INR 27,900; Pune–Mumbai 8 / 21 / INR 6,620; Mumbai–Pune 10 / 29 / INR 9,730; Mumbai–Goa 7 / 17 / INR 15,450; Goa–Mumbai 16 / 38 / INR 37,440; Pune–Goa 8 / 24 / INR 22,100; Hyderabad–Pune 10 / 18 / INR 14,220.
- R2, bus types above INR 60,000 in non-cancelled bookings: AC Seater INR 67,750; AC Sleeper INR 70,000.
- R3, trips without any bookings: ids 13, 17, 20, and 50.
- R4, stale held bookings before the cutoff: 12 rows; ids 8, 11, 14, 25, 28, 58, 63, 78, 104, 105, 106, and 107.
- R5, ledger totals: charge 90 entries / INR 195,670; refund 12 entries / INR 12,965.

### Part B — API checkpoints W01–W28

These requests were run in order against a freshly seeded isolated SQLite database. Tokens are omitted.

- W01, `GET /health`: HTTP 200, `{"status":"ok"}`.
- W02, wrong-password Aarav login: HTTP 401, `Wrong email or password`.
- W03, `GET /auth/me` as Aarav: HTTP 200, id 5, `aarav@mail.test`, role `passenger`; no password hash in the response.
- W04, `GET /auth/me` without a token: HTTP 401.
- W05, register `new.user@mail.test`: HTTP 201; response contains `access_token` and `token_type: bearer`.
- W06, register that email again: HTTP 400, `Email already registered`.
- W07, register with password `short`: HTTP 422, `Password must be 8 to 72 bytes`.
- W08, `GET /trips`: HTTP 200, total 40; page 1 ids `[2, 3, 4, 5, 7, 8, 9, 10, 12, 13]`; first item is trip 2, Bengaluru–Chennai, Highway Kings, AC Sleeper, INR 920, 26 seats left.
- W09, `GET /trips?origin=Pune&destination=Goa`: HTTP 200, total 4, ids `[42, 43, 44, 45]`.
- W10, `GET /trips?max_fare=600`: HTTP 200, total 12; first-page ids `[5, 8, 9, 10, 22, 23, 24, 25, 27, 28]`.
- W11, `GET /trips?origin=pune&destination=goa&max_fare=800`: HTTP 200, total 2, ids `[42, 43]`.
- W12, `GET /trips?page=2&limit=15`: HTTP 200, total 40; ids `[20, 22, 23, 24, 25, 27, 28, 29, 30, 32, 33, 34, 35, 37, 38]`.
- W13, `max_fare=0` and `limit=51`: HTTP 422 for both.
- W14, `GET /trips/22`: HTTP 200, Pune–Mumbai, Highway Kings, 2026-12-01 18:00:00, AC Seater, INR 280, 35 seats left; `/trips/999`: HTTP 404.
- W15, passenger calls `GET /operator/summary`: HTTP 403.
- W16, operator summary: HTTP 200; revenue INR 182,705; confirmed 62, cancelled 18, completed 16, held 14; busiest route Goa to Mumbai, 38 seats.
- W17, release stale holds: HTTP 200, released 12 ids `[8, 11, 14, 25, 28, 58, 63, 78, 104, 105, 106, 107]`; repeat call released 0.
- W18, operator summary after release: HTTP 200; revenue INR 182,705; confirmed 62, cancelled 30, completed 16, held 2; busiest route Goa to Mumbai, 34 seats.
- W19, Aarav books 3 seats on trip 22: HTTP 201, booking 111, INR 840, status `held`; trip then has 32 seats left.
- W20, invalid booking checks: seats 0 → HTTP 422; seats 7 → 422; trip 999 → 404; departed trip 1 → 400; operator booking → 403; request without token → 401.
- W21, Aarav books six seats on trip 15 four times: HTTP 201 for ids 112–115, INR 8,940 each; seats left becomes 0; one more seat request → HTTP 400, `Only 0 seats are left`.
- W22, pay booking 111 as Diya → HTTP 403; as Aarav → HTTP 200, `confirmed`; repeat payment → HTTP 400.
- W23, operator summary: HTTP 200; revenue INR 183,545; confirmed 63, cancelled 30, completed 16, held 6; Bengaluru to Hyderabad, 47 seats.
- W24, booking 111 lifecycle: Aarav setting `boarded` → 403; conductor setting `completed` → 400; `held` → 422; `boarded` → 200; repeating `boarded` → 400; `completed` → 200; Aarav cancelling completed booking → 400.
- W25, cancellation/refund: booking 3 (Dev) → 200, INR 740; booking 18 (Ishaan) → 200, INR 2,034; booking 1 (Rohan) → 200, INR 0, retry → 400; booking 6 (Kabir) → 200, INR 0; booking 2 by Rohan → 403.
- W26, operator `GET /bookings?status=held`: HTTP 200, total 5, ids `[38, 112, 113, 114, 115]`.
- W27, `GET /bookings` as Aarav → HTTP 200, total 15, first-page ids `[22, 27, 28, 35, 41, 62, 72, 82, 91, 106]`; conductor → 403; operator → HTTP 200, total 115.
- W28, operator summary: HTTP 200; revenue INR 180,771; confirmed 59, cancelled 34, completed 17, held 5; Bengaluru to Hyderabad, 45 seats.

### CORS checks

- OPTIONS /trips from Origin http://localhost:5500 requesting GET and authorization returned HTTP 200, echoed the allowed origin, allowed the authorization header, and included credentials.
- OPTIONS /trips from Origin http://localhost:5501 returned HTTP 400 Disallowed CORS origin and no access-control-allow-origin header.
- Assessment pair, OPTIONS /bookings with Access-Control-Request-Method: POST: Origin http://localhost:5500 returned HTTP 200 and access-control-allow-origin: http://localhost:5500. Origin http://evil.test returned HTTP 400 (Disallowed CORS origin) and no access-control-allow-origin header.

### Part C — Algorithms and assistant checkpoints

- C01, merge_sorted([1, 4, 7], [2, 4, 6]): [1, 2, 4, 4, 6, 7].
- C02, second_highest_fare([100, 500, 500, 250]): 250.
- C03, duplicate_bookings with a duplicated passenger/trip pair: [(1, 10)].
- C04, pairs_for_budget_nested([100, 200, 300, 400], 500): ([(0, 3), (1, 2)], 6).
- C05, pairs_for_budget_hashed([100, 200, 300, 400], 500): ([(0, 3), (1, 2)], 4).
- C06, cosine_similarity([1, 0], [1, 1]): approximately 0.7071067811865475.

- C1 reference data: `second_highest_fare` = 1500; duplicate pairs `[(6, 15), (15, 48), (18, 47), (20, 43)]`. For budget 1000, both pair functions returned `[(0, 25), (2, 24), (23, 42), (27, 42)]`; nested comparisons = 1225 and hashed lookups = 50. For budget 1500, both returned `[(0, 34), (2, 33), (17, 29), (20, 30), (20, 43), (25, 40), (35, 45), (35, 47), (42, 44), (45, 46), (46, 47)]`.
- C2, route 1 timetable: either operator order returned trip ids `[2, 3, 4, 5]` in departure order; Highway Kings with an unmatched second operator returned `[2, 4]`; route 999 returned HTTP 404.
- C3, `/ai/search`: Pune–Goa under INR 800 → HTTP 200, total 2, ids `[42, 43]`; Mumbai–Goa AC Sleeper under INR 1,200 → 200, total 0; non-AC Hyderabad–Pune → 200, total 2, ids `[47, 48]`; anything leaving Chennai → 200, total 4, ids `[7, 8, 9, 10]`; cheap bus to Bengaluru within INR 600 → 200, total 3, ids `[8, 9, 10]`; `hello there` and Delhi–Jaipur under INR 500 → HTTP 502.
- C4, advisory search top three: cancellation/refund → ids 1 (0.4042), 3 (0.3397), 8 (0.2981); luggage → 2 (0.6236), 6 (0.2722), 3 (0.2265); seat-hold timer → 5 (0.6025), 7 (0.2683), 3 (0.2631); child ticket → 7 (0.4243), 3 (0.2774), 8 (0.1826). Query `q=ab` → HTTP 422.

### Part D — Browser checkpoints

- F1, fresh browser database: opening the page showed 10 trip cards and `40 trips found`.
- F2, submitted origin `Pune` and destination `Goa` with max fare blank: 4 cards, `4 trips found`, first card `Pune to Goa`; request query `origin=Pune&destination=Goa`.
- F3, fresh browser run: maximum fare `abc`, then `0`; both submissions showed `Max fare must be a positive whole number`.
- F4, cleared origin and destination and set max fare to INR 600: `12 trips found`, 10 cards.
- F5, origin `Delhi` with other filters blank: 0 cards and `No trips found`.
- F6, with `seatdesk_token` cleared, searched Pune to Goa and clicked Book one seat while signed out: `Please log in first`; no booking request was sent.
- F7, wrong-password sign-in for `diya@mail.test`: `localStorage.getItem('seatdesk_token')` returned `null`. The expected page message is `Wrong email or password`.
- F8, correct sign-in for `diya@mail.test`: stored token had three JWT parts (two dots). The expected page message is `Logged in as diya@mail.test`.
- F9, clicked Book one seat on the first Pune–Goa card (trip 42): after reload, message remained `Seat held: booking #111, INR 620`.
- F10, the first Pune–Goa card showed 40 seats after booking, down from 41.

Seed data reference: python seed_data.py prints {'users': 20, 'routes': 10, 'trips': 50, 'bookings': 110, 'ledger': 102}. The loader prints loaded: users=20 routes=10 trips=50 bookings=110 ledger=102.

### Additional security and final-state checks

- Final W28 database: 115 bookings and 105 ledger rows, including 14 refunds; booking 111 status `completed`.
- A tampered JWT signature sent to `GET /auth/me` returned HTTP 401, `Invalid or expired token`; the token was not recorded.
- `POST /bookings` schedules its notification with FastAPI `BackgroundTasks` after committing the booking; the notification runs after the response.
