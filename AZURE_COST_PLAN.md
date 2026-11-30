# FoodSavo — Azure Cost Plan

**Budget:** $100 Azure for Students credit · **Target:** ≥ 7 months, ~$14/month average

## What is actually deployed (checked with `az`, read-only, Nov 16 2026)

| Resource | Resource group | Region | SKU | Price source | Monthly (730 h) |
|---|---|---|---|---|---|
| `foodsavo-plan` App Service plan (Linux) → `foodsavo-api` | foodsavo-rg-uae | **UAE North** | B1 | Azure Retail Prices API: $0.022/h | **$16.06** |
| `foodsavo-web` Static Web App | foodsavo-rg-uae | East Asia | Free | Free tier | $0.00 |
| `api.foodsavo.com` hostname binding | foodsavo-rg-uae | — | — | — | $0.00 |
| 2 × `managedEnvironment-…Oidc` identities (left from an earlier Container Apps attempt) | foodsavo-rg | Southeast Asia | — | identities are not billed | $0.00 |
| PostgreSQL | Neon (not Azure) | AWS us-east-2 | Free tier | — | $0.00 |
| Object storage (uploads, ML models) | Neon (not Azure) | us-east-2 | Free tier | — | $0.00 |
| **Total Azure** | | | | | **≈ $16.06** |

Prices from `https://prices.azure.com/api/retail/prices` (meter "Azure App Service Basic Plan - Linux", B1).
Check the Azure portal → Cost Management for your real meter usage; Azure for Students credit is consumed at retail rates.

### The problem with the current setup

1. **Budget:** $100 ÷ $16.06 ≈ **6.2 months**, short of the 7-month target.
2. **Latency:** the API runs in the UAE while the database is in Ohio (Neon us-east-2). Every SQL query crosses that
   distance, and a single page can make several queries. US customers also reach the API through the UAE.

### Recommendation (needs your approval: it changes production)

Move the backend plan to **East US** (Linux B1 $0.017/h ≈ **$12.41/month** → $100 lasts ≈ **8 months**), next to Neon
us-east-2 and US customers.

Safe migration order (no downtime for the frontend, short API cutover):
1. `az group create -n foodsavo-rg-us -l eastus`
2. `az appservice plan create -n foodsavo-plan-us -g foodsavo-rg-us --sku B1 --is-linux`
3. `az webapp create -n foodsavo-api-us -g foodsavo-rg-us -p foodsavo-plan-us --deployment-container-image-name ghcr.io/<you>/foodsavo/foodsavo-api:latest`
4. Copy app settings (see list below) to the new app; verify `https://foodsavo-api-us.azurewebsites.net/health`.
5. Add `api.foodsavo.com` to the new app, update the DNS CNAME, bind the managed certificate.
6. After 48 h with no traffic on the old app, stop it, then delete `foodsavo-rg-uae`'s App Service plan **only** (keep the Static Web App or recreate it; it's free either way).

Until then, stop the API when you are not testing (`az webapp stop`); note a **stopped app on a B1 plan is still billed**.
Only deleting or scaling the plan down stops the charge.

## Services deliberately not used

| Not used | Why |
|---|---|
| Azure Database for PostgreSQL | Neon free tier covers the pilot at $0 |
| Azure Blob Storage | Neon object storage at $0 |
| Redis / Service Bus | No always-on workers; forecasts, POS sync and retention run on demand |
| Separate ML compute | Forecast training runs in the API process (≈3 s per location on B1) |
| Application Insights | Log ingestion is billed per GB; container logs are enough for the pilot |
| AKS / autoscale | One B1 instance; no autoscale rules, so cost can't grow on its own |
| Paid AI APIs | Forecasting is XGBoost + a statistical baseline, in-process |

## Scheduled work without paid infrastructure

Nothing runs on a timer today. POS sync, forecast refresh and data retention are triggered from the app.
If you want nightly runs later, a free GitHub Actions cron calling an authenticated endpoint costs $0.

## Budget alert

```powershell
az consumption budget create --budget-name foodsavo-budget --amount 14 --time-grain Monthly `
  --start-date 2026-12-01 --end-date 2027-12-01 --category cost `
  --notifications "{\"actual80\":{\"enabled\":true,\"operator\":\"GreaterThan\",\"threshold\":80,\"contactEmails\":[\"you@example.com\"]}}"
```
(Azure for Students may not support budgets via CLI; if this fails, set it in Portal → Cost Management → Budgets.)

## Backups

- **Neon:** point-in-time restore is available on the free tier for a limited window. Before each deployment that
  adds columns, create a branch in the Neon console named `pre-deploy-YYYY-MM-DD` (instant, no extra cost).
- **Monthly offline dump:** `pg_dump "<connection string from Neon console>" -Fc -f foodsavo-YYYY-MM.dump`
  Store it outside the repo. Never paste the connection string into docs or commit it.
- **Customer-level export:** owners can download all their data at Settings → Data & privacy.

## Environment variables (App Service → Configuration)

| Variable | Required | Notes |
|---|---|---|
| `ENVIRONMENT` | yes | `production` |
| `DATABASE_URL` | yes | Neon connection string |
| `JWT_SECRET` | **yes** | ≥ 32 random chars. The API **refuses to start** in production without it. `python -c "import secrets; print(secrets.token_hex(32))"` |
| `ACCESS_TOKEN_MINUTES` / `REFRESH_TOKEN_DAYS` | no | defaults 60 / 30 |
| `ALLOWED_ORIGINS` | yes | e.g. `https://foodsavo.com,https://www.foodsavo.com`. `*.foodsavo.com` is always allowed. Preview hosts (`*.azurestaticapps.net`, `*.vercel.app`) are **no longer trusted automatically**; add the exact URL if you need one. |
| `APP_BASE_URL` / `API_BASE_URL` | yes | `https://foodsavo.com` / `https://api.foodsavo.com` (used in email links and Square redirects) |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `NEON_STORAGE_BUCKET` | recommended | Neon object storage. Without it, pending imports fall back to the container's temp disk. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` | for email | Brevo: host `smtp-relay.brevo.com`, port `587`, user = SMTP login from Brevo → SMTP & API (not your email), password = SMTP key (`xsmtpsib-…`). `EMAIL_FROM` must be a verified Brevo sender (`FoodSavo <support@foodsavo.com>`). Free plan: 300 emails/day. |
| `PAYPAL_ME_HANDLE` | for billing | Your PayPal.me name, e.g. `foodsavo` → customers get `https://paypal.me/foodsavo/297.00USD` |
| `PAYPAL_EMAIL` | for billing | Shown to customers who pay from the PayPal app. Set this and/or the handle; both empty = pilot mode |
| `PLATFORM_ADMIN_EMAILS` | **for billing** | Your FoodSavo login email(s). Only these accounts see *Confirm payments* and get "payment reported" emails |
| `BILLING_GRACE_DAYS` / `PAYMENT_REQUEST_TTL_DAYS` | no | defaults 7 / 14 |
| `POS_ENCRYPTION_KEY` | for POS | Fernet key: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Losing it means customers must reconnect. |
| `SQUARE_APPLICATION_ID`, `SQUARE_APPLICATION_SECRET`, `SQUARE_ENVIRONMENT` | for Square | From the Square Developer Dashboard. Register redirect URL `https://api.foodsavo.com/pos-integrations/square/callback`. Start with `sandbox`. |
| `MAX_UPLOAD_MB` / `MAX_UPLOAD_ROWS` | no | defaults 10 / 100000 |
| `RAZORPAY_*`, `JWT_EXPIRY_HOURS` | obsolete | Razorpay checkout is retired; can be removed |

## PayPal billing (manual confirmation)

How it works:
1. Customer (owner/admin) picks a plan on **Plans & billing**. The server computes the amount
   (price × locations) and creates a request with a reference like `FS-0042-7K3Q`.
2. The customer pays with your PayPal.me link (amount pre-filled) or to `PAYPAL_EMAIL`, writing the reference
   in the note, then enters the PayPal transaction ID in FoodSavo.
3. You get an email (if SMTP is set) and the request appears under **More → Confirm payments (staff)**.
4. In PayPal, check the amount, the reference in the note and that the payment is *completed* (not pending
   or eCheck). Then **Confirm** (activates or extends the plan; mismatched amounts need an explicit tick) or
   **Reject** with a reason. The customer is emailed either way.

Rules built in:
- Nothing becomes paid without a staff confirmation; the customer can't set the amount.
- Each PayPal transaction ID can only be used once.
- No automatic renewal. Renewing on the same plan extends from the current end date. A change of plan or
  location count starts a new period from the confirmation date; unused time isn't credited automatically.
  Give credit by confirming a lower amount with "accept different amount".
- After a paid period ends, the account keeps access for `BILLING_GRACE_DAYS` (7) and is shown as
  "renewal due", then features lock. "Cancel at period end" skips the grace period.
- **Refunds and chargebacks** happen in PayPal. If you refund, the plan isn't revoked automatically.
  Ask the customer to cancel, or let it lapse.
- **Use a PayPal Business account** and have customers pay as *goods and services*, not friends and family.
  This gives both sides PayPal's protection. PayPal deducts its fees from what you receive, so the amount
  received will be lower than the amount due unless you raise your prices to cover the fees.
