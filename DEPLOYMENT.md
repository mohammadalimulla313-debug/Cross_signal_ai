# CrossSignal AI — Deployment & Operations Guide

## 1. Environment Configuration

Copy the environment templates before deploying or starting locally:

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

Required / recommended production environment variables (`backend/.env`):

| Variable | Purpose | Production Recommendation |
|---|---|---|
| `SECRET_KEY` | HMAC signing key for bearer session tokens | Set a cryptographically random >=32-char secret; never use the example default |
| `REQUIRE_AUTH` | Enforce authentication on `/api/*` | Keep `true` |
| `ALLOWED_ORIGINS` | Comma-separated CORS allowlist | Restrict to your exact HTTPS origin(s), e.g. `https://soc.example.edu` |
| `DATABASE_URL` | SQLAlchemy DB connection string | Use a persistent volume path for SQLite or managed PostgreSQL |
| `UPLOAD_DIR` | Preserved raw uploaded files (`.eml`, `.txt`, `.csv`) | Mount persistent read-write storage |
| `EXPORT_DIR` | Generated case PDFs and reports | Mount persistent read-write storage |
| `MODEL_DIR` | Versioned `.joblib` TF-IDF + LogisticRegression bundles | Mount persistent storage |
| `BACKUP_DIR` | SQLite snapshot backups (`POST /api/system/backup`) | Mount persistent storage |
| `URLHAUS_API_KEY` | Optional URLhaus API key | Leave blank if offline/unconfigured; system reports `not_configured` honestly |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Session expiry window | `30`–`120` minutes |

Frontend environment (`frontend/.env`):
- Integrated single-origin hosting (FastAPI serves `frontend/dist`): `VITE_API_BASE_URL=/api`
- Split origin deployment: `VITE_API_BASE_URL=https://api.example.com/api`

---

## 2. Persistent Storage Warning (Critical)

Do **not** deploy SQLite (`crosssignal.db`), `backend/uploads/`, `backend/models/`, or `backend/backups/` onto an ephemeral container filesystem (e.g., default PaaS container disks), or uploaded evidence, analyst decisions, and user accounts will be lost on container restart. Mount persistent disks for all data directories or point `DATABASE_URL` at managed PostgreSQL.

---

## 3. Build & Run

### Local Development

```powershell
# Backend (port 8000) — use python -m uvicorn on Windows hosts with Application Control
python -m uvicorn backend.app.main:app --reload --port 8000

# Frontend Vite dev server (port 5173)
Set-Location frontend
npm run dev
```

### Integrated Production Mode

1. Build the static React bundle (includes Light/Dark theme assets under `dist/images/`):
   ```powershell
   Set-Location frontend
   npm ci
   npm run build
   ```
2. Verify `frontend/dist/images/theme-light-background.png` and `frontend/dist/images/theme-dark-background.jpg` exist.
3. Start FastAPI without `--reload` (behind HTTPS reverse proxy such as Nginx, Caddy, or cloud ALB):
   ```powershell
   python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --workers 1
   ```
   *(Use `--workers 1` with SQLite to avoid write-lock contention, or switch `DATABASE_URL` to PostgreSQL before scaling workers.)*

---

## 4. Health Checks & Verification

- **HTTP Health Check**: `GET /api/health` returns per-subsystem status (`api`, `database`, `file_processing`, `ml_model`, `semantic_model`, `threat_intelligence`, `background_jobs`).
- **Database Backup**: Administrators can snapshot SQLite cleanly via `POST /api/system/backup` or **Administration → Settings → Data Management**.
- **Automated Test Suite**:
  ```powershell
  python -m pytest -v backend/tests/test_api.py
  ```
