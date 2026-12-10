# SMARTGUARD AI

SMARTGUARD AI is a trust-aware predictive-maintenance platform for industrial equipment. It combines sensor trust assessment, machine-learning diagnostics, explainable outputs, maintenance RAG guidance, alert management, and an ESP32-ready device-ingestion boundary.

## Current status

- **Phase I:** complete local software demonstration
- **Phase II:** device-ready architecture only
- **Physical hardware:** not claimed or marked connected unless an authenticated device sends telemetry

All generated replay and demo measurements are labelled `DEMO`, `SYNTHETIC`, or `REPLAY`.

## Architecture

- Frontend: React 19, Vite, TypeScript, Tailwind CSS, Recharts, Lucide
- Backend: FastAPI, Pydantic, SQLAlchemy
- Database: SQLite for the local quickstart; PostgreSQL for Docker/production
- ML: NumPy, Pandas, Scikit-learn, Isolation Forest, Random Forest, optional XGBoost
- Knowledge: local chunk retrieval; optional OpenAI or Gemini provider
- UI modules: overview, equipment, live monitoring, trust center, diagnostics, datasets, replay, fault injection, copilot, alerts, reports, model registry, and settings

## Local installation

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example ..\.env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The API is available at `http://127.0.0.1:8000`, with Swagger UI at `http://127.0.0.1:8000/docs`.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

The application seeds three demo assets, synthetic measurements, an approved knowledge base, and baseline trained models on first startup.

### Demo login

- Email: `engineer@smartguard.ai`
- Password: `SmartGuard@2026`

## Docker

```powershell
docker compose up --build
```

Services run on:

- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`
- PostgreSQL: `localhost:5432`

## Deploying the frontend

The frontend is a Vite single-page application using React Router. Deploy the **`frontend` directory** as the Vercel project root:

1. Import the repository in Vercel.
2. Set **Root Directory** to `frontend`.
3. Use the Vite preset. Build command: `npm run build`; output directory: `dist`; install command: `npm install`.
4. Add `VITE_API_BASE_URL` as an environment variable, set to the public base URL of the deployed FastAPI backend (for example `https://your-api.example.com`). Do not include `/api` at the end.
5. Redeploy after setting or changing environment variables; Vite embeds this value at build time.

`frontend/vercel.json` and `frontend/netlify.toml` configure SPA fallback so direct visits and refreshes on client-side routes resolve to the app instead of returning a host-level 404.

The frontend deployment alone does **not** host the Python API. Deploy `backend` as a persistent Python web service and connect it to a managed PostgreSQL database. Configure the backend with `DATABASE_URL`, a unique `SECRET_KEY`, and `CORS_ORIGINS` containing the exact public frontend origin (for example `https://your-project.vercel.app`). Use persistent storage for uploaded files, documents, and model artifacts if those features must survive service restarts. Do not use the development credentials or secrets from `.env.example` in production.

## Database setup

Local SQLite data persists in `backend/smartguard_ai.db`. SQLAlchemy creates and seeds the schema automatically on startup.

For PostgreSQL, set `DATABASE_URL` as in `.env.example` before starting the backend. Alembic configuration is included in `backend/alembic.ini`; application startup uses schema creation for the local quickstart.

## Demo workflows

1. Open **Overview** to inspect seeded assets and telemetry.
2. Use **Equipment** to add assets and configure sensor bounds.
3. Use **Live Monitoring** or **Dataset Studio** for manual readings and CSV imports.
4. Use **Replay Lab** to run repeatable synthetic scenarios.
5. Use **Fault Injection Lab** to test dropout, drift, bias, noise, flatline, and spike detection.
6. Use **AI Diagnostics** for trust-gated model inference and feature explanations.
7. Ask **Maintenance Copilot** about the seeded SOPs.
8. Create and resolve alerts in **Alerts & Logs**.
9. Run saved-data evaluation in **Reports & Evaluation**.

## CSV imports

Upload a CSV, preview it, map source columns to `temperature`, `vibration`, `rpm`, `current`, `timestamp`, and optional `label`, then import accepted rows. Invalid numeric values, missing required values, and negative RPM values are rejected. The original upload is saved for provenance.

AI4I 2020 imports do not create synthetic vibration values. Only the mapped fields available in the source dataset are populated.

## Machine learning

The Isolation Forest pipeline provides an unsupervised baseline; anomaly scores are not failure probabilities. Random Forest training is used only when suitable labelled records exist. Model artifacts are stored in `models/`, with metadata and evaluation metrics saved in the database.

Train a model from the API:

```text
POST /api/ml/train
{
  "equipment_id": 1,
  "model_type": "ISOLATION_FOREST",
  "contamination": 0.1
}
```

## Maintenance Copilot

Leave `LLM_PROVIDER=fallback` to use deterministic local passage retrieval without an external model. To enable generated answers, configure the provider on the **backend host** (not in Vercel's frontend variables), then restart/redeploy the backend:

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=your-provider-key
OPENAI_MODEL=gpt-4o-mini
```

Or use Gemini:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-provider-key
GEMINI_MODEL=gemini-2.0-flash
```

The Copilot page reports whether it is using an LLM or local retrieval and surfaces provider failures instead of silently pretending an LLM answered. Check `GET /api/knowledge/status` to see the configured provider state; it never returns API keys. Every answer remains grounded in retrieved passages and requires human review. The assistant does not execute equipment commands or replace qualified maintenance review.

## ESP32 future integration

The `/api/devices/ingest` endpoint validates device identity, shared-secret authentication, sequence numbers, timestamps, and numeric payload fields. The seed includes offline ESP32-ready records only. The seed token is for local demonstration and must be replaced before real deployment.

## Testing

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q

cd ..\frontend
npm test
npm run build
npm run lint
```
