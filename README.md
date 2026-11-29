# CrossSignal AI – Explainable Cross-Channel Scam Intelligence and Digital Forensics System

## 1. Project Overview
CrossSignal AI is an explainable cybersecurity intelligence and digital forensics platform built to discover, analyse, correlate, and document potentially related scam incidents across **Email (`.eml`)**, **SMS (`.txt`, `.csv`)**, and **Call Transcripts (`.txt`, `.csv`)**.

## 2. Project Objectives
- Ingest heterogeneous scam reports across multiple communication channels while preserving raw evidence and SHA-256 provenance.
- Extract and normalize forensic indicators (`url`, `domain`, `phone`, `email`, `organisation`, `date`, `amount`) with exact character offsets.
- Train and run a supervised TF-IDF + Logistic Regression scam classifier strictly separated from cross-report linkage scoring.
- Correlate reports across channels using deduplicated exact entity matching, IDF entity rarity weighting, cosine semantic similarity, temporal proximity, and optional URLhaus threat intelligence.
- Keep analysts in the loop: candidate relationships are never auto-confirmed and require documented investigator decisions.

## 3. Architecture
- **Frontend (`frontend/`)**: React 19 + TypeScript + Vite + Cytoscape.js + Lucide React SOC dashboard with Dark (`#080F1F`) and Light modes, collapsible grouped sidebar, `Ctrl+K` Command Palette, Global Search, Notifications, and 24 workspace sections.
- **Backend (`backend/`)**: FastAPI + SQLAlchemy + SQLite (`crosssignal.db`), NetworkX evidence graph builder, Scikit-learn ML & TF-IDF cosine engine, ReportLab PDF generator, PBKDF2-HMAC-SHA256 + HMAC token RBAC (`administrator`, `investigator`, `viewer`), and background job tracker.

## 4. Technology Stack
- **Backend**: Python 3.14, FastAPI, SQLAlchemy 2, SQLite, Pydantic v2, NetworkX, Scikit-learn, Pandas, BeautifulSoup4, ReportLab, HTTPX, Pytest.
- **Frontend**: React 19, TypeScript, Vite 6, Cytoscape.js, Lucide React.

## 5. Folder Structure
```text
Cross_signal_ai/
├── backend/
│   ├── app/
│   │   ├── main.py, config.py, database.py
│   │   ├── api/routes/      # auth, health, dashboard, reports, extraction, classification, correlation, graph, clusters, cases, timeline, intelligence, evidence, notifications, search, views, exports, evaluation
│   │   ├── core/            # permissions (PBKDF2/HMAC/RBAC), security (SSRF guard, path safety, rate limit), logging, exceptions
│   │   ├── models/          # 19 SQLAlchemy tables
│   │   ├── schemas/         # Pydantic v2 schemas
│   │   ├── services/        # parsers, NLP extractor/normalizer, correlation, graph, clusters, TI, evidence integrity, notifications, search, PDF/CSV exports, evaluation
│   │   ├── ml/              # TF-IDF + LogisticRegression training, model_loader, prediction, evaluation
│   │   ├── workers/         # DB-backed background job tracker
│   │   └── utils/           # validators & heuristic scoring
│   ├── tests/test_api.py    # Automated 28-domain backend test suite
│   ├── uploads/, models/, exports/, backups/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── App.tsx, api.ts, types.ts, styles.css
│   │   ├── components/CommandPalette.tsx
│   │   └── views/           # Overview, Search, Notifications, Upload, Reports, Detection, Entities, Correlation, ThreatIntel, EvidenceExplorer, Graph, Clusters, Timeline, Cases, Workspace, SavedViews, Performance, Datasets, Exports, Health, AuditLogs, Settings
│   ├── package.json
│   └── .env.example
├── SmishViz-Project/        # Public SmishTank dataset & research notebooks
└── README.md
```

## 6. Installation
```powershell
python -m pip install -r backend/requirements.txt
cd frontend
npm install
```

## 7. Environment Configuration
- Backend: copy `backend/.env.example` to `backend/.env` and configure `SECRET_KEY`, `URLHAUS_API_KEY` (optional), `ALLOWED_ORIGINS`, `REQUIRE_AUTH=true`.
- Frontend: copy `frontend/.env.example` to `frontend/.env` (`VITE_API_BASE_URL=/api` or `http://localhost:8000/api`).
- Never commit `.env` or secret tokens.

## 8. Backend Startup
```powershell
python -m uvicorn backend.app.main:app --reload --port 8000
```
*(Use `python -m uvicorn` on Windows hosts where Application Control blocks `uvicorn.exe`.)*

## 9. Frontend Startup
- **Integrated mode**: Build frontend (`cd frontend && npm run build`) and visit `http://127.0.0.1:8000`.
- **Dev mode**: Run `cd frontend && npm run dev` (`http://localhost:5173`).

### Demo RBAC Accounts (Seeded on Startup)
- **Administrator**: `admin@crosssignal.ai` / `Admin@123`
- **Lead Investigator**: `investigator@crosssignal.ai` / `Investigator@123`
- **SOC Viewer**: `viewer@crosssignal.ai` / `Viewer@123`

## 10. Database Configuration
SQLite (`crosssignal.db`) with 19 normalized tables (`users`, `reports`, `entities`, `report_entities`, `relationships`, `relationship_evidence`, `clusters`, `cluster_reports`, `investigation_cases`, `case_reports`, `analyst_decisions`, `timeline_events`, `threat_intelligence_results`, `model_versions`, `audit_logs`, `evidence_integrity`, `notifications`, `saved_views`, `processing_jobs`). SQLAlchemy engine is structured for straightforward migration to PostgreSQL via `DATABASE_URL`. Backups can be triggered via `POST /api/system/backup` into `backend/backups/`.

## 11. Dataset Preparation
- **Public Dataset**: `SmishViz-Project/dataset/analysisdataset.csv` loaded with `dataset_classification='public'`.
- **Synthetic Benchmark**: Multi-channel positive campaigns (`email`, `sms`, `call_transcript`), benign controls, and hard negatives (shared URL shorteners, shared public bank brands, shared toll-free numbers) loaded with `dataset_classification='synthetic'`.

## 12. Model Training
TF-IDF (`ngram_range=(1,2)`) + balanced Logistic Regression (`POST /api/classification/train`) trains exclusively on explicitly labelled records (`suspicious` vs `non_suspicious`) with stratified train/test splitting and saves versioned artifacts to `backend/models/`.

## 13. NLP Pipeline
Parses `.eml` (headers + stripped HTML/plain body), `.txt`, and `.csv` -> preprocesses text -> extracts `url`, `domain`, `phone`, `email`, `organisation`, `date`, `amount` with character offsets -> applies type-specific conservative normalization (`entity_normalizer.py`) and marks common public indicators (`bit.ly`, public brands, toll-free numbers).

## 14. Correlation Methodology
Combines 5 documented signals into a normalized `[0, 1]` heuristic priority score (never presented as a calibrated probability):
1. Deduplicated exact entity matching (canonical host deduplication prevents URL + domain double-counting)
2. IDF entity rarity weighting (`0.15x` discount on common public brands, toll-free numbers, and URL shorteners)
3. Cosine semantic similarity (`SentenceTransformer` when cached locally, deterministic TF-IDF word+char fallback otherwise)
4. Temporal proximity (distinguishing `report_metadata` dates from `upload_time_fallback`)
5. Optional URLhaus threat intelligence (`confirmed_match`, `no_match`, `unavailable`, `not_configured`)

## 15. API Documentation
Interactive OpenAPI docs available at `http://127.0.0.1:8000/docs` covering `/api/health`, `/api/auth/*`, `/api/dashboard/overview`, `/api/reports/*`, `/api/analysis/*`, `/api/entities/*`, `/api/classification/*`, `/api/correlation/*`, `/api/graph/*`, `/api/clusters/*`, `/api/cases/*`, `/api/timeline`, `/api/intelligence/*`, `/api/evidence/*`, `/api/notifications/*`, `/api/search`, `/api/views`, `/api/jobs`, `/api/exports/*`, `/api/system/backup`, `/api/evaluation/*`, and `/api/audit`.

## 16. Testing
```powershell
python -m pytest -v backend/tests/test_api.py
```

## 17. Security
- PBKDF2-HMAC-SHA256 password hashing + HMAC-SHA256 signed tokens + backend RBAC enforcement.
- SSRF protection blocking private/loopback/link-local IP ranges in URL enrichment.
- Safe upload filename sanitization, extension/size checks, path traversal prevention, rate limiting, untrusted HTML script stripping, and SHA-256 integrity verification.

## 18. Deployment
- Mount persistent volumes for `DATABASE_URL` (or switch to managed PostgreSQL), `UPLOAD_DIR`, `EXPORT_DIR`, `MODEL_DIR`, and `BACKUP_DIR` (do not rely on ephemeral container filesystems).
- Set strong `SECRET_KEY`, explicit `ALLOWED_ORIGINS`, `REQUIRE_AUTH=true`, and terminate TLS/HTTPS at the reverse proxy.

## 19. Limitations
- Relationship scores are heuristic prioritisation aids, not proof of common attacker attribution.
- Offline environments without cached `all-MiniLM-L6-v2` or `en_core_web_sm` automatically use deterministic TF-IDF cosine similarity and regex/lexicon NER fallbacks.
- SHA-256 verification checks local hash consistency and does not constitute legally certified chain of custody without institutional legal/operational controls.

## 20. Future Enhancements
- Live WebSocket event streaming for multi-analyst collaborative sessions.
- Asynchronous Celery/Redis worker pool for multi-million-message scale.
- Additional threat-intelligence connectors (VirusTotal, PhishTank, WHOIS/RDAP).
