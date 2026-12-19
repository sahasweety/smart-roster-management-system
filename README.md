# RosterFlow — Intelligent Workforce Planning & Operations Management

Enterprise SaaS workforce planning, deterministic monthly rostering, and grounded AI operations intelligence built for the **DataStraw AI + Tech Internship Assessment**.

## Architecture & Tech Stack
- **Frontend (`frontend/`)**: Next.js 16 (App Router), TypeScript, Tailwind CSS, Lucide Icons, Recharts.
- **Backend (`backend/`)**: Python 3.14, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, Google OR-Tools (CP-SAT).
- **Database**: PostgreSQL 16 (configured via `docker-compose.yml`).
- **AI Layer**: Isolated backend-only LLM provider (`OPENAI_API_KEY`) with deterministic fallbacks and predefined read-only query tools.

## Database Schema Highlights
- `employee_brand_process_assignments`: Exact `(employee_id, brand_id, process_id)` eligibility.
- `shift_definitions`: Real `start_time`, `end_time`, `is_overnight`, `max_concurrent_processes`.
- `roster_employee_days` vs. `roster_assignments`: Separates employee-day availability/rest from individual brand-process-shift allocations.
- `roster_periods`: Versioned rosters with partial unique index `uq_current_published_roster` enforcing one active published roster per `(month, year)`.
- `operating_calendars`: Process-specific precedence over brand-level calendars.

## Scheduling Engine (OR-Tools CP-SAT)
- **Hard Constraints**: Exact eligibility, approved leave/comp-off/availability locks, operating calendars, real time-boundary shift overlaps (including overnight), daily/per-shift capacity, unique-employee coverage (`COUNT(DISTINCT employee_id) >= min_daily_staff`), and 7-day rolling mandatory weekly rest.
- **Soft Constraints**: Primary assignment affinity, preferred weekly offs, and workload fairness (`min(max_load - min_load)`).
- **Publishing Gate**: `POST /api/v1/rosters/{id}/publish` blocks publishing (`422`) if any mandatory conflict remains.

## Local Setup & Commands
```bash
# 1. Environment
cp .env.example .env

# 2. Start PostgreSQL
docker compose up -d postgres

# 3. Backend setup & migrations
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 4. Run Backend Tests
pytest -v

# 5. Frontend setup
cd ../frontend
npm install
npm run dev
```

## Deployment (Render + Vercel)
- **Backend (Render)**:
  - Root Directory: `backend` (or use root `render.yaml`)
  - Build Command: `pip install -r requirements.txt`
  - Start Command: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
  - Health Check: `/health`
  - Required Env Vars: `DATABASE_URL`, `SECRET_KEY`, `ENVIRONMENT=production`, `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
  - Optional AI Env Vars: `OPENAI_API_KEY`, `GEMINI_API_KEY`
  - Initial Production Seed (run once manually): `python -c "from app.core.database import SessionLocal; from app.seed.seed_data import seed_database; db = SessionLocal(); print(seed_database(db)); db.close()"`
- **Frontend (Vercel)**:
  - Root Directory: `frontend`
  - Required Env Var: `NEXT_PUBLIC_API_URL=https://<your-render-api>.onrender.com/api/v1`

## Sample Data & Demo Accounts
- **Seeded Scale**: 36 employees, 4 pods (with pod leads), 15 D2C brands (12 single-resource [80%], 3 multi-resource [20%]), 5 processes (`CS`, `ACC`, `RET`, `NDR`, `ESC`), 3 shift definitions (`DAY`, `AFT`, `NIGHT`).
- **Demo Users** (seeded in `seed_data.py`): `ops.director@rosterflow.io` (`admin`), `manager@rosterflow.io` (`ops_manager`).
