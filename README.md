# NexGen Smart Traffic Controller & Emergency Response System

A simulation-first emergency response coordination, real-world road routing, and traffic signal preemption platform built with FastAPI, SQLAlchemy, WebSockets, OpenStreetMap/OSRM, and optional Supabase cloud synchronization.

> **Safety Notice:** This platform is **simulation-only** and does **not** control real public traffic signals. All signal states, green-wave corridors, and priority overrides operate exclusively inside the software simulator for coordination, testing, and demonstration purposes.

---

## Live Application Links

| Resource | URL |
| :--- | :--- |
| **Operational Hub (Home)** | https://nexgen-smart-traffic-controller-system.onrender.com |
| **Sign-In Portal** | https://nexgen-smart-traffic-controller-system.onrender.com/login |
| **Agency Registration** | https://nexgen-smart-traffic-controller-system.onrender.com/register |
| **Interactive API Docs (Swagger)** | https://nexgen-smart-traffic-controller-system.onrender.com/docs |
| **Health Check** | https://nexgen-smart-traffic-controller-system.onrender.com/health |
| **GitHub Repository** | https://github.com/Sandesh731/NexGen-Smart-Traffic-Controller-System-with-Emergency-Response |

---

## Live Demo Walkthrough Video

- **Full HD Walkthrough Video (H.264 MP4, 1280×720):** [Watch / Download `docs/media/demo.mp4`](docs/media/demo.mp4)

![NexGen Live Platform Walkthrough](docs/media/demo.gif)

---

## System Architecture & Workflow Diagrams

### 1. Platform Architecture & Real-Time Data Flow

```mermaid
flowchart TB
    subgraph Clients["Agency Web Consoles - HTML / JS / Leaflet OSM"]
        HUB["Operational Hub /"]
        AMB["Ambulance Cockpit /ambulance"]
        HOSP["Hospital ER Dashboard /hospital"]
        TMC["Control Room TMC /control-room"]
        OFF["Field Officer Terminal /officer"]
        ADM["Admin Console /admin"]
    end

    subgraph Backend["FastAPI Platform - nexgen.apps.api.main"]
        REST["REST API Endpoints /api/*"]
        WS["WebSocket Hub /ws/live"]
        AUTH["PBKDF2 + JWT Auth & RBAC"]
        SIM["Signal & Patrol Simulator - 2s tick"]
        ROUTE["Routing Engine - OSRM / ORS / Fallback"]
    end

    subgraph Storage["Dual-Store Persistence"]
        SQLITE[("SQLite Local DB")]
        SB[("Supabase PostgREST Cloud")]
    end

    Clients -->|HTTPS REST| REST
    Clients <-->|WSS Telemetry| WS
    REST --> AUTH
    REST --> ROUTE
    REST --> SQLITE
    SIM -->|Phase & Patrol Ticks| SQLITE
    SIM -->|Broadcast Events| WS
    REST -->|Queue Async Write| SB
    SQLITE <-->|On-Demand Sync| SB
```

### 2. Emergency Corridor & Green-Wave Preemption Lifecycle

```mermaid
sequenceDiagram
    actor Medic as Ambulance Crew
    participant API as FastAPI Routing Engine
    participant Sim as Signal Simulator
    actor TMC as Control Room
    actor Hosp as Hospital ER
    actor Officer as Field Officer

    Medic->>API: POST /api/trips/start (Origin, Hospital, Triage)
    API->>API: Calculate OSRM road route and filter corridor signals
    API-->>Medic: Return route polyline, ETA, and corridor signals
    API->>Sim: Activate GREEN wave on corridor intersections
    Sim-->>TMC: Broadcast trip_started and signals_tick
    Sim-->>Hosp: Broadcast incoming ambulance and live ETA banner
    Sim-->>Officer: Broadcast emergency siren proximity alert
    loop Every 3s during run
        Medic->>API: POST /api/trips/id/gps (lat, lng, speed)
        API-->>Hosp: Update live ETA and distance
        API-->>TMC: Update ambulance marker on grid
    end
    Hosp->>API: POST /api/hospital/acknowledge/id (Mobilize Trauma Team)
    Medic->>API: POST /api/trips/id/end (Arrived at Hospital)
    API->>Sim: Restore all corridor signals to NORMAL cycle
    Sim-->>TMC: Broadcast trip_ended and restored timing
```

### 3. Multi-Agency Registration & Admin Approval Flow

```mermaid
flowchart LR
    REG["Submit Registration /register"] --> PENDING["Account Status: PENDING"]
    PENDING --> BLOCK["Login Blocked Until Approved"]
    PENDING --> REVIEW{"Admin Review /admin"}
    REVIEW -->|Approve| APPROVED["Status: APPROVED"]
    REVIEW -->|Reject with Reason| REJECTED["Status: REJECTED"]
    APPROVED --> LOGIN["Sign In /login and Issue JWT"]
    LOGIN --> ROLE{"Role Redirect"}
    ROLE -->|EMERGENCY_VEHICLE_USER| AMB["/ambulance"]
    ROLE -->|HOSPITAL_STAFF| HOSP["/hospital"]
    ROLE -->|TRAFFIC_CONTROL_OPERATOR| TMC["/control-room"]
    ROLE -->|FIELD_OFFICER| OFF["/officer"]
    ROLE -->|SYSTEM_ADMINISTRATOR| ADM["/admin"]
```

---

## Live Working Interfaces

### 1. Operational Hub (`/`)

Unified multi-agency gateway with live WebSocket grid status, 1-click emergency scenario dispatch, and direct access to every terminal.

![Operational Hub Home](docs/media/01-portal-home.png)

### 2. Agency Sign-In (`/login`) & Official Registration (`/register`)

Role-based authentication (`POST /api/auth/login`) with quick-select agency personnel directory, plus registration (`POST /api/auth/register`) that places new applicants in `PENDING` verification status until administrator approval.

| Sign-In Portal (`/login`) | Official Registration (`/register`) |
| :---: | :---: |
| ![Sign-In Portal](docs/media/02-login.png) | ![Agency Registration](docs/media/03-register.png) |

### 3. Ambulance Cockpit (`/ambulance`)

Paramedic console displaying live speed telemetry (`KM/H`), active priority run (`TRIP-172446`), OSRM road-following route to GMC Apex Trauma Center, remaining distance/ETA, corridor signals radar, and 1-tap `REQUEST PRIORITY CORRIDOR`.

![Ambulance Cockpit](docs/media/04-ambulance-cockpit.png)

### 4. Hospital Emergency Intake Dashboard (`/hospital`)

Real-time trauma receiving board displaying the `HIGH PRIORITY INBOUND AMBULANCE` alert banner, live incoming ETA, ER/ICU bed availability, `Mobilize Trauma Team` acknowledgement, and pre-arrival triage readiness checklist.

![Hospital ER Dashboard](docs/media/05-hospital-dashboard.png)

### 5. Traffic Management Center — Control Room (`/control-room`)

Central traffic command center displaying 12 connected Nagpur intersections on OpenStreetMap, live Red/Yellow/Green countdowns, individual intersection overrides (`Force Green`, `Hold Red`, `Auto`), and `FORCE GREEN WAVE CORRIDOR`.

![Control Room TMC](docs/media/06-control-room.png)

### 6. Field Officer Tactical Terminal (`/officer`)

Patrol unit interface showing nearby intersection tactical radar (`Clear Wave` quick actions), live patrol map, and field incident reporting (`VEHICLE_COLLISION`, `GRIDLOCK_CONGESTION`, `MANUAL_TRAFFIC_CONTROL`, `HAZARD_OBSTRUCTION`).

![Field Officer Terminal](docs/media/07-field-officer.png)

### 7. Governance & Security Admin Console (`/admin`)

System administrator console for approving/rejecting pending accounts, monitoring Supabase cloud sync & telemetry history, inspecting the live city grid map across 15 Nagpur hospitals, and resetting active simulation corridors.

![Admin Governance Console](docs/media/08-admin-console.png)

---

## Seeded Agency Accounts (Demo / Evaluation)

You can sign in at [/login](https://nexgen-smart-traffic-controller-system.onrender.com/login) using the quick-select agency buttons or the credentials below:

| Role | Email | Password | Status |
| :--- | :--- | :--- | :--- |
| `SYSTEM_ADMINISTRATOR` | `admin@nexgen.gov` | `Admin@1234` | `APPROVED` |
| `TRAFFIC_CONTROL_OPERATOR` | `operator@traffic.gov` | `Traffic@1234` | `APPROVED` |
| `HOSPITAL_STAFF` | `nurse@generalhospital.org` | `Hospital@1234` | `APPROVED` |
| `FIELD_OFFICER` | `officer.davis@metro.police` | `Officer@1234` | `APPROVED` |
| `EMERGENCY_VEHICLE_USER` | `medic.rodriguez@ems.city` | `Medic@1234` | `APPROVED` |

*(Two additional seeded accounts — `candidate.miller@cityems.org` and `triage.patel@communityhealth.org` with password `Pending@1234` — start in `PENDING` status for testing the admin approval workflow.)*

---

## Tech Stack & Project Structure

- **Backend:** FastAPI, Uvicorn, SQLAlchemy, Pydantic, PyJWT, HTTPX, WebSockets
- **Database:** SQLite (`nexgen_traffic.db` local persistence) + optional Supabase PostgREST dual-store sync
- **Frontend:** Vanilla HTML/CSS/JS + Leaflet (`unpkg.com` CDN) + OpenStreetMap & OSRM
- **Deployment:** Docker, Docker Compose, Render (`render.yaml`), `Procfile`

```text
.
├── docs/media/                    # Live interface screenshots, demo.mp4 & demo.gif
├── nexgen/
│   ├── apps/api/
│   │   ├── main.py                # FastAPI app, REST routes, WebSocket & HTML serving
│   │   ├── auth.py                # PBKDF2 password hashing, JWT auth, RBAC, audit helper
│   │   ├── database.py            # SQLAlchemy models & session management
│   │   ├── history_router.py      # /api/history/* & /api/supabase/* endpoints
│   │   ├── seed_data.py           # Nagpur hospitals, signals, vehicles & agency accounts
│   │   ├── simulation.py          # Background signal cycle & patrol simulation loop
│   │   └── static/                # HTML consoles, CSS, and client JS
│   ├── database/
│   │   ├── supabase_client.py     # Async PostgREST client
│   │   ├── apply_supabase_migrations.py
│   │   ├── migrations/            # Supabase SQL schema
│   │   ├── policies/              # Supabase RLS policies
│   │   └── seeds/                 # Supabase SQL seed data
│   ├── services/
│   │   ├── routing.py             # OSRM / OpenRouteService / fallback routing
│   │   └── supabase_sync.py       # Background async queue & full local-to-cloud sync
│   └── tests/integration/         # End-to-end API, routing, WebSocket & history tests
├── Dockerfile
├── docker-compose.yml
├── render.yaml
├── Procfile
├── deploy.bat
├── deploy.sh
├── requirements.txt
└── .env.example
```

---

## Local Setup & Running

### 1. Python Virtual Environment

```bash
git clone https://github.com/Sandesh731/NexGen-Smart-Traffic-Controller-System-with-Emergency-Response.git
cd NexGen-Smart-Traffic-Controller-System-with-Emergency-Response
cp .env.example .env

python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate

pip install -r requirements.txt
uvicorn nexgen.apps.api.main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000` (or `http://127.0.0.1:8000/login`).

*(Alternatively, run `deploy.bat` on Windows or `./deploy.sh` on Linux/macOS.)*

### 2. Docker Compose

```bash
docker compose up --build
```

The server runs on `http://localhost:8000` (container health checks target `/health` in `Dockerfile` and `/api/signals` in `docker-compose.yml`).

### 3. Environment Variables

Core variables in `.env.example` and optional runtime environment variables:

- `JWT_SECRET` — Secret key for signing JWT access tokens (auto-generated on Render via `render.yaml`)
- `DATABASE_URL` — Optional SQLAlchemy connection string (defaults to `sqlite:///./nexgen_traffic.db`)
- `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` — Optional cloud sync
- `OPENROUTESERVICE_API_KEY` — Optional fallback routing key (OSRM requires no key)
- `OPENAI_BASE_URL`, `OPENAI_MODEL` — Optional local OpenAI-compatible LLM endpoint (e.g., Ollama) for `/api/agent/chat`

---

## Running Tests

```bash
pytest nexgen/tests -v
```

Runs the integration suite (`test_full_system.py` and `test_supabase_history.py`) covering HTML routes, static assets, health checks, authentication, RBAC admin endpoints, signal overrides, trip lifecycle, WebSocket ping/pong, routing, and history/export endpoints.

---

## Security Posture & Audit Notes

### Controls Currently in Place

- **Secrets Hygiene:** `.env` is untracked and listed in `.gitignore`; no live API keys or `service_role` tokens are committed in the repository.
- **Password Storage:** PBKDF2-HMAC-SHA256 with a random 16-byte salt and 100,000 iterations, compared with `hmac.compare_digest` (`nexgen/apps/api/auth.py`).
- **Parameterized Queries:** Database operations use SQLAlchemy ORM queries without raw SQL string interpolation.
- **Admin RBAC & Approval Gate:** Newly registered users start as `PENDING` and cannot sign in until approved by a `SYSTEM_ADMINISTRATOR`; admin approval, rejection, audit log, and simulation reset endpoints require `SYSTEM_ADMINISTRATOR` (or `TRAFFIC_CONTROL_OPERATOR` for reset).
- **Render Secret Generation:** `render.yaml` configures `JWT_SECRET` with `generateValue: true`.

### Hardening Checklist for Non-Demo / Production Deployment

Because this repository is configured as an accessible simulation and demonstration platform, address the following before any restricted production rollout:

1. **Require Auth on Operational Endpoints:** Enforce `require_user` / `require_roles(...)` on signal override, trip control, hospital bed update, officer GPS/incident, directory, history, and Supabase sync routes, as well as `/ws/live`.
2. **Disable Demo Auth & Credentials in UI:** Remove `/api/auth/demo-login/{role}` and the pre-filled credential buttons in `login.html` / `index.html`.
3. **Require Persistent `JWT_SECRET` in Production:** Fail fast on startup when `JWT_SECRET` is unset in `APP_ENV=production` rather than generating an ephemeral per-process secret (`auth.py`).
4. **Restrict CORS & Registration Roles:** Replace `allow_origins=["*"]` with explicit trusted origins and enforce a strict role allowlist on `POST /api/auth/register`.
5. **Harden Token Storage & DOM Rendering:** Move JWTs from `localStorage` to `HttpOnly; Secure; SameSite` cookies and escape dynamic values instead of interpolating into `innerHTML`.
6. **Tighten Supabase RLS:** Restrict `anon` write policies in `nexgen/database/policies/002_supabase_rls_policies.sql` so writes go exclusively through authenticated backend `service_role` requests.
