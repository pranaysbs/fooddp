# FoodSavo

**Restaurant demand and operations intelligence for US franchise operators and multi-location groups.**

FoodSavo forecasts how many of each menu item a store will sell, turns that into prep lists and ingredient
orders using real recipes and stock, tracks waste, and reports the financial impact against a baseline.

## Stack

React 18 + Tailwind · FastAPI + SQLAlchemy · PostgreSQL (Neon) · XGBoost + seasonal baseline · PayPal (manual confirmation) · Square OAuth ·
Azure App Service (API) + Azure Static Web Apps (web)

## Product map

| Area | Web page | API prefix |
|---|---|---|
| Store "Today" view | `/store` | `/hq/store/{id}` |
| Franchise HQ dashboard (Growth) | `/hq` | `/hq/overview`, `/hq/overview.csv` |
| Item sales import wizard (CSV/XLSX, auto column mapping) | `/import` | `/importer/*`, `/imports/*` |
| Manual item sales | — | `/sales/items` |
| Square POS sync (Growth) | `/integrations` | `/pos-integrations/*` |
| Demand forecast (Location × Date × Daypart × Item) | `/forecast` | `/forecast/*` |
| Recipes & ingredient purchasing data | `/recipes` | `/menu/*` |
| Kitchen prep list | `/prep` | `/prep/*` |
| Stock, deliveries, valuation, expiry | `/stock`, `/inventory` | `/stock/*`, `/inventory/*` |
| Purchasing recommendations | `/purchasing` | `/purchasing/recommendations` |
| Waste tracking | `/waste` | `/waste/*` |
| ROI (baseline, verified vs estimated savings, monthly report) | `/roi` | `/roi/*` |
| Team, locations, regions, privacy controls | `/settings` | `/organizations/*`, `/privacy/*` |
| Plans & billing (PayPal, staff-confirmed) | `/plans` | `/billing/*` |
| Payment confirmations (FoodSavo staff only) | `/admin/payments` | `/billing/admin/*` |

Full endpoint list: [API_DOCUMENTATION.md](API_DOCUMENTATION.md) (regenerate with `python backend/scripts/gen_api_docs.py`).

## Local development

```powershell
# backend (uses SQLite by default — do NOT point a local run at the production DATABASE_URL)
cd backend
copy .env.example .env
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000

# tests (always use an isolated SQLite DB)
python -m pytest tests -q

# frontend
cd ../frontend
npm install
npm start
```

## Deployment & cost

See [AZURE_COST_PLAN.md](AZURE_COST_PLAN.md) (actual resources, prices, environment variables, PayPal/Square setup,
backups) and [AZURE_DEPLOY.md](AZURE_DEPLOY.md) (step-by-step commands).
