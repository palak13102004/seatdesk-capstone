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

### Observed so far

- C01, `merge_sorted([1, 4, 7], [2, 4, 6])`: printed `[1, 2, 4, 4, 6, 7]`.
- C02, `second_highest_fare([100, 500, 500, 250])`: printed `250`.
- C03, `duplicate_bookings` with duplicate passenger/trip input: printed `[(1, 10)]`.
- C04, `pairs_for_budget_nested([100, 200, 300, 400], 500)`: printed `([(0, 3), (1, 2)], 6)`.
- C05, `pairs_for_budget_hashed([100, 200, 300, 400], 500)`: printed `([(0, 3), (1, 2)], 4)`.
- C06, `cosine_similarity([1, 0], [1, 1])`: printed approximately `0.7071067811865475`.
- R1, bookings by route: 10 rows. Route counts/seats/INR totals were Bengaluru–Chennai 6/24/16,440; Chennai–Bengaluru 9/21/12,230; Bengaluru–Hyderabad 11/27/33,070; Hyderabad–Bengaluru 7/21/27,900; Pune–Mumbai 8/21/6,620; Mumbai–Pune 10/29/9,730; Mumbai–Goa 7/17/15,450; Goa–Mumbai 16/38/37,440; Pune–Goa 9/25/22,720; Hyderabad–Pune 10/18/14,220.
- R2, non-cancelled totals over INR 60,000: AC Seater INR 67,750; AC Sleeper INR 70,000.
- R3, trips with no bookings: ids 13, 17, 20, 50 (zero bookings each).
- R4, stale held bookings before the cutoff: 12 rows, ids 8, 11, 14, 25, 28, 58, 63, 78, 104, 105, 106, 107.
- R5, ledger totals: charge 91 entries / INR 196,560; refund 13 entries / INR 13,766.
- CORS-01, preflight from `http://localhost:5500` for `GET /trips` requesting `authorization`: HTTP 200; allowed origin echoed, authorization allowed, credentials enabled, and `X-Process-Time` present.
- CORS-02, preflight from `http://localhost:5501` for `GET /trips` requesting `authorization`: HTTP 400 `Disallowed CORS origin`; response had no `access-control-allow-origin` header.
- Auth validation, empty registration body: response listed required fields `email`, `password`, and `full_name` as missing (HTTP status was not included in the pasted response).
- Auth validation, short password `short`: response `{"detail":"Password must be 8 to 72 bytes"}` (HTTP status was not included in the pasted response).
- Auth validation, duplicate registration for `diya@mail.test`: response `{"detail":"Email already registered"}` (HTTP status was not included in the pasted response).
- Auth validation, login for `diya@mail.test` with an incorrect password: response `{"detail":"Wrong email or password"}` (HTTP status was not included in the pasted response).
- Browser fare validation: nonnumeric max fare showed `Max fare must be a positive whole number`.
- Browser fare filter: max fare INR 600 showed 12 matching trips.
- Browser unauthenticated booking: after removing the stale SeatDesk token, clicking `Book one seat` showed `Please log in first` without creating a booking.
- Seed loader, verified against an isolated SQLite database in the Codex work folder to preserve the existing project DB: printed `loaded: users=20 routes=10 trips=50 bookings=110 ledger=102`.

- W01, `GET /health`: HTTP 200; response body `{"status":"ok"}`; response header `X-Process-Time: 0.028674` was present.
- W08, `GET /trips` with `page=1` and `limit=10`: HTTP 200; total 40, page 1, limit 10; ids `[2, 3, 4, 5, 7, 8, 9, 10, 12, 13]`. The first item was Bengaluru to Chennai, Highway Kings, AC Sleeper, fare INR 920, with 26 seats left.
- W09, `GET /trips?origin=pune&destination=goa&page=1&limit=10`: HTTP 200; total 4, page 1, limit 10; returned trip ids 42–45, all Pune to Goa.
- W10, `GET /trips?max_fare=600&page=1&limit=10`: HTTP 200; total 12 matching trips; page 1 returned 10 items, all with fares at or below INR 600.
- W11, `GET /trips?page=2&limit=10`: HTTP 200; total 40, page 2, limit 10; returned 10 trip items (first id 14, last id 25).
- W12, `GET /trips/42`: HTTP 200; returned trip 42, Pune to Goa, Highway Kings, Non-AC Seater, fare INR 620, with 40 seats left.
- W13, `GET /trips/999`: HTTP 404; response body `{"detail":"Unknown trip"}`.
- W14, `POST /auth/login` with the seeded passenger credentials: HTTP 200; returned `token_type: bearer` and an access token.
- W15, `GET /auth/me` before authorizing Swagger with that token: HTTP 401; response body `{"detail":"Not authenticated"}`. Repeat after authorization to verify the authenticated user.
- W16, after authorizing Swagger with the login token, `GET /auth/me`: HTTP 200; user id 6, `diya@mail.test`, Diya Rao, role `passenger`.
- W17, authorized passenger `GET /bookings?page=1&limit=10`: HTTP 200; total 10 bookings, page 1, limit 10; booking #111 appeared as trip 42, one seat, INR 620, status `held`.
- W18, authorized passenger `GET /bookings?status=held&page=1&limit=10`: HTTP 200; total 2 held bookings, ids 63 and 111.
- W19, authorized passenger `POST /bookings` with `{"trip_id":45,"seats":1}`: HTTP 201; created booking #112 for one seat, INR 890, status `held`.
- W20, `GET /trips/45` after booking #112: HTTP 200; Pune to Goa, fare INR 890, `seats_left` decreased to 37.
- W21, payment of booking #112: response showed passenger id 6, 1 seat, and status `confirmed`.
- W22, authorized `GET /bookings?status=confirmed&page=1&limit=10`: HTTP 200; total 4 confirmed bookings; booking #112 appeared for trip 45, one seat, INR 890.
- W23, authorized `POST /bookings/112/cancel` after payment: HTTP 200; booking #112 status changed to `cancelled`, with `refund_inr: 801`.
- W24, `GET /bookings?status=cancelled&page=1&limit=10` on 2026-12-05: HTTP 401; `{"detail":"Invalid or expired token"}`. Log in again, reauthorize Swagger with the fresh token, and retry this filter.
- W25, authorized retry of `GET /bookings?status=cancelled&page=1&limit=10` with a fresh login token: HTTP 200; total 4 cancelled bookings; booking #112 appeared for trip 45, one seat, INR 890.
- W26, authorized passenger `GET /operator/summary`: HTTP 403; response body `{"detail":"Not enough permissions"}`. The logged-in user has the `passenger` role, so operator access is denied.
- W27, `GET /routes/1/timetable?operator_a=highway%20kings&operator_b=coastline%20express`: HTTP 200 with an empty array. Operator names were submitted lowercase; retry with the exact seeded capitalization (`Highway Kings`, `Coastline Express`) because the endpoint matches names exactly.
- W28, `GET /routes/1/timetable?operator_a=Highway%20Kings&operator_b=Coastline%20Express`: HTTP 200; returned four departures sorted by time, trip ids 2, 3, 4, and 5, alternating between the two operators.
- W29, `GET /advisories/search?q=cancellation%20refund&top_k=3`: HTTP 200; returned three ranked results: “Cancellation and refund policy” (score 0.4951), “Delayed departure” (0.1826), and “Boarding time” (0.1387).
- W30, `POST /ai/search` with `{ "query": "Find AC buses from Pune to Goa under 1000" }`: HTTP 200; parsed filters were Pune to Goa, max fare INR 1,000, AC Seater; one matching trip, id 45, Coastline Express, fare INR 890, with 38 seats left.
- Browser booking: searched Pune to Goa and successfully held booking `#111` for INR 620. The page showed 40 seats left for that trip after the booking.

The known verification results above are recorded. Compare any remaining assessment-specific API or browser checklist with the submitted requirements before marking those checkpoints complete.

Seed data reference: `python seed_data.py` prints `{'users': 20, 'routes': 10, 'trips': 50, 'bookings': 110, 'ledger': 102}`. The loader is expected to print `loaded: users=20 routes=10 trips=50 bookings=110 ledger=102` each time it runs.
