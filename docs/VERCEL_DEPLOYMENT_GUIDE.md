# FreshMart ERP — Vercel Serverless & Neon PostgreSQL Deployment Guide

## 1. Architecture Overview

- **Unified Vercel Multi-Service Project (`vercel.json` `services`):**
  - **`frontend` (`frontend/`, Vite):** React 18 + Vite SPA served via Vercel Edge CDN with SPA fallback rewrites.
  - **`backend` (`backend/`, FastAPI):** FastAPI ASGI (`app/main.py`) routed at `/api/*` and `/health`, using SQLAlchemy `NullPool` + `prepare_threshold=None` over Neon's `-pooler` endpoint.
  - **Database:** Neon PostgreSQL 18 (`neondb`, 38 tables) with TLS (`sslmode=require`).
  - **Notifications:** Database-backed (`notifications` table) with 15-second active-tab polling and automatic alert toasts (replacing persistent WebSockets in serverless mode).

---

## 2. Step-by-Step GitHub & Vercel Deployment

### Step 1 — Push Repository to GitHub
1. Ensure `backend/.env` and `backend/local_preview.db` are **not** committed (`.gitignore` excludes `.env`, `*.db`, `.venv/`, `node_modules/`, `dist/`).
2. Commit and push your repository to GitHub:
   ```bash
   git init
   git add .
   git commit -m "Configure FreshMart ERP for Vercel Serverless + Neon PostgreSQL"
   git remote add origin https://github.com/<your-org>/<your-repo>.git
   git push -u origin main
   ```

### Step 2 — Import Project into Vercel
1. Sign in to [vercel.com](https://vercel.com) and click **Add New → Project**.
2. Import your GitHub repository.
3. Keep **Root Directory** as `.` (repository root).
4. Vercel automatically reads [vercel.json](file:///D:/SuperMarket_inventory/vercel.json) in **Multi-Service** mode:
   - **`frontend` service (`frontend/`):** Vite framework preset with SPA rewrites to `/index.html`
   - **`backend` service (`backend/`):** FastAPI framework preset (`app/main.py`, Python `3.12` via [backend/.python-version](file:///D:/SuperMarket_inventory/backend/.python-version) and [backend/pyproject.toml](file:///D:/SuperMarket_inventory/backend/pyproject.toml))
   - **Routing:** `/api/(.*)` and `/health` → `backend`; all other routes → `frontend`

### Step 3 — Configure Required Environment Variables in Vercel
In **Project Settings → Environment Variables** (apply to **Production** and **Preview**), add:

| Variable | Required | Value / Notes |
|---|---|---|
| `ENVIRONMENT` | Yes | `production` |
| `SERVERLESS_MODE` | Yes | `true` *(also auto-enabled when `VERCEL=1`)* |
| `DATABASE_URL` | Yes | Neon **pooled** connection string (`postgresql://neondb_owner:<PASSWORD>@ep-billowing-leaf-bemcs5mp-pooler.c-9.us-east-2.aws.neon.tech/neondb?sslmode=require`) — **do not** include `hostaddr=` on Vercel |
| `JWT_SECRET_KEY` | Yes | Random 32+ char string (e.g., `python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `FIELD_ENCRYPTION_KEY` | Yes | Valid Fernet key (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`) |
| `CORS_ORIGINS` | Recommended | Comma-separated custom domains (e.g., `https://erp.yourdomain.com`). Vercel preview/prod URLs are also auto-included. |
| `VITE_API_BASE_URL` | Optional | `/api/v1` (default when omitted) |
| `BILLING_WEBHOOK_MAX_SKEW_SECONDS` | Optional | `300` |
| `RATE_LIMIT_LOGIN_PER_MINUTE` | Optional | `10` |

> [!IMPORTANT]
> **Do not** copy `&hostaddr=3.147.219.177` from local `backend/.env` into Vercel! Vercel's cloud DNS resolves Neon's `-pooler` hostname dynamically, whereas hardcoding an IP would break if Neon rotates compute IPs.

### Step 4 — Database Migrations (Neon)
Run Alembic migrations from your local machine or CI against Neon's **direct (non-pooler)** URL before deploying schema changes:
```powershell
cd backend
$env:DATABASE_URL="postgresql+psycopg://neondb_owner:<PASSWORD>@ep-billowing-leaf-bemcs5mp.c-9.us-east-2.aws.neon.tech/neondb?sslmode=require"
.\.venv\Scripts\alembic.exe upgrade head
```
*(Your Neon database is already at `0001_initial` with all 38 tables and seeded data.)*

### Step 5 — Connect Client Custom Domain & HTTPS
1. In Vercel **Project Settings → Domains**, add your client's domain (e.g., `erp.freshmart.com`).
2. Add the DNS `CNAME` (`cname.vercel-dns.com`) or `A` (`76.76.21.21`) record shown by Vercel at your domain registrar.
3. Vercel automatically provisions and renews **Let's Encrypt TLS/HTTPS** certificates and redirects HTTP → HTTPS.
4. Add `https://erp.freshmart.com` to `CORS_ORIGINS` in Vercel Environment Variables and redeploy.

### Step 6 — Production Verification Checklist
1. Visit `https://erp.freshmart.com/api/health` → expect `{"status":"ok","environment":"production","serverless":true}`.
2. Visit `https://erp.freshmart.com/login` → sign in as Super Admin (`admin@freshmart.com`) and verify all 4 branches load.
3. Sign in as a Branch Manager (`mgr1@freshmart.com`) → verify branch isolation and test creating/adjusting stock.
4. Confirm Neon PostgreSQL persists changes and notifications appear in the alert bell within 15 seconds.

---

## 3. Known Limitations & Estimated Monthly Hosting Costs

### Known Serverless Limitations
1. **No Persistent WebSockets on Vercel:** Replaced with Neon DB-backed `notifications` + 15-second foreground polling (`AppLayout.tsx`).
2. **Cold Starts:** First request after idle may take ~1–3 seconds for Python/SQLAlchemy initialization (and ~0.5–1.5s if Neon compute wakes from scale-to-zero).
3. **30-Second Function Timeout:** Configured in `vercel.json` (`maxDuration: 30`); long background billing polling workers should be triggered via Vercel Cron Jobs or an external worker if polling replaces webhooks.
4. **Commercial Use Licensing:** Vercel's **Hobby** tier (\$0) is strictly non-commercial; live commercial supermarket production requires **Vercel Pro**.

### Estimated Monthly Hosting Costs (5–10 ERP Users Across 4 Branches)

| Tier | Vercel | Neon PostgreSQL | Total / Month |
|---|---|---|---|
| **Testing / Staging (Non-Commercial)** | Hobby (\$0) | Free Tier (\$0 — 0.5 GB storage, 190 compute hrs) | **\$0 / month** |
| **Commercial Production (Recommended)** | Pro (\$20 / team seat) | Neon Launch (~\$19/mo) or Usage (~0–\$19/mo) | **~\$20–\$39 / month** |
