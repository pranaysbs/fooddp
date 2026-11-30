# FoodSavo API reference

Generated from the running application (`python backend/scripts/gen_api_docs.py`).
Interactive docs with request/response schemas: `https://api.foodsavo.com/docs`.

Authentication: `Authorization: Bearer <access_token>` from `/auth/login`. Access tokens last `ACCESS_TOKEN_MINUTES`; renew with `POST /auth/refresh`. Every endpoint is scoped to the caller's organization; location-scoped endpoints return 404 for locations the caller can't access.

Error format: `{"detail": "human-readable message"}`. 402 = feature not in plan or trial ended.

## analytics

| Method | Path | Description |
|---|---|---|
| GET | `/analytics/demand` | Get demand trend analytics. |
| GET | `/analytics/food-cost` | Get food cost analytics. |
| GET | `/analytics/predictions/accuracy` | Get prediction accuracy metrics. |
| GET | `/analytics/summary` | Get overall analytics summary. |
| GET | `/analytics/waste` | Get waste tracking analytics. |

## auth

| Method | Path | Description |
|---|---|---|
| POST | `/auth/accept-invite` | Invited users set their own password with the token from their invitation email. |
| POST | `/auth/change-password` |  |
| POST | `/auth/forgot-password` | Always returns the same message so it can't be used to discover registered emails. |
| POST | `/auth/login` |  |
| POST | `/auth/logout` |  |
| POST | `/auth/logout-all` | Revoke every session for this user on every device. |
| GET | `/auth/me` |  |
| POST | `/auth/refresh` |  |
| POST | `/auth/reset-password` |  |
| POST | `/auth/send-verification` |  |
| POST | `/auth/signup` | Create the user, their organization and a 14-day free trial. |
| POST | `/auth/verify-email` |  |

## billing

| Method | Path | Description |
|---|---|---|
| GET | `/billing/admin/accounts` | Paid and lapsed accounts with renewal dates, so you know whom to follow up with. |
| GET | `/billing/admin/payment-requests` |  |
| POST | `/billing/admin/payment-requests/{request_id}/confirm` |  |
| POST | `/billing/admin/payment-requests/{request_id}/reject` |  |
| POST | `/billing/cancel` | Access continues until the end of the paid period; nothing is renewed after that. |
| GET | `/billing/history` |  |
| GET | `/billing/payment-requests` |  |
| POST | `/billing/payment-requests` |  |
| POST | `/billing/payment-requests/{request_id}/cancel` |  |
| POST | `/billing/payment-requests/{request_id}/submit` |  |
| GET | `/billing/plans` |  |
| POST | `/billing/resume` |  |
| GET | `/billing/status` |  |

## dashboard

| Method | Path | Description |
|---|---|---|
| GET | `/dashboard/history` |  |
| GET | `/dashboard/stats` |  |
| GET | `/dashboard/top-menu-items` | Return the most frequently logged menu items for this org. |

## feedback

| Method | Path | Description |
|---|---|---|
| POST | `/feedback/` |  |
| GET | `/feedback/accuracy` |  |

## forecast

| Method | Path | Description |
|---|---|---|
| GET | `/forecast` |  |
| GET | `/forecast/accuracy` | Compare stored forecasts with what was actually sold, for past dates. |
| POST | `/forecast/generate` |  |
| GET | `/forecast/runs` |  |
| GET | `/sales/items` |  |
| POST | `/sales/items` |  |

## hq

| Method | Path | Description |
|---|---|---|
| GET | `/hq/overview` |  |
| GET | `/hq/overview.csv` |  |
| GET | `/hq/store/{location_id}` |  |

## importer

| Method | Path | Description |
|---|---|---|
| POST | `/importer/confirm` | Step 3 — apply the mapping and write data to the database. |
| POST | `/importer/preview` | Step 1 of the import wizard. |
| GET | `/importer/templates` | List available sample template downloads. |
| GET | `/importer/templates/{name}` | Download a sample CSV template. |
| POST | `/importer/validate-mapping` | Step 2 of the import wizard — validate the user's column mapping before committing. |

## imports

| Method | Path | Description |
|---|---|---|
| GET | `/imports/` | List import and sync history for the organization. |
| GET | `/imports/{job_id}` | Get a specific import job's details. |

## inventory

| Method | Path | Description |
|---|---|---|
| POST | `/inventory/` | Create inventory record for an ingredient at a location. |
| GET | `/inventory/location/{location_id}` | Get all inventory items for a location. |
| GET | `/inventory/location/{location_id}/low-stock` | Get low stock items (current < reorder level). |
| POST | `/inventory/upload` | Bulk-upload inventory from a CSV or XLSX file. |
| PUT | `/inventory/{inventory_id}` | Update inventory stock levels. |
| GET | `/inventory/{inventory_id}/days-remaining` | Calculate days of stock remaining. |

## leads

| Method | Path | Description |
|---|---|---|
| GET | `/leads/` | List all leads (admin only). |
| POST | `/leads/` | Create a new lead (public endpoint). |
| GET | `/leads/stats/summary` | Get lead conversion stats. |
| GET | `/leads/{lead_id}` | Get a specific lead. |
| PUT | `/leads/{lead_id}` | Update lead status and notes. |

## meals

| Method | Path | Description |
|---|---|---|
| GET | `/meals/` | List meal logs for current organization. |
| POST | `/meals/` | Create a meal log entry. |
| POST | `/meals/upload` | Bulk-upload historical sales / meal-log data from a CSV or XLSX file. |
| GET | `/meals/{meal_id}` | Get a specific meal log. |

## menu

| Method | Path | Description |
|---|---|---|
| POST | `/menu/` | Create a menu for a location. |
| GET | `/menu/ingredients` | List all ingredients for the organization. |
| POST | `/menu/ingredients` | Create an ingredient for the organization. |
| PUT | `/menu/ingredients/{ingredient_id}` |  |
| PUT | `/menu/items/{item_id}/recipes` | Replace all recipe lines for a menu item. |
| POST | `/menu/items/{menu_id}` | Add an item to a menu. |
| GET | `/menu/location/{location_id}/items` | All menu items (with recipes) on this location's menus. |
| GET | `/menu/{location_id}` | Get all menus for a location. |

## organizations

| Method | Path | Description |
|---|---|---|
| GET | `/organizations/me` | Get current user's organization. |
| PUT | `/organizations/me` | Update current organization's profile. |
| GET | `/organizations/{org_id}/locations` | List all locations for an organization. |
| POST | `/organizations/{org_id}/locations` | Create a new location for the organization. |
| GET | `/organizations/{org_id}/locations/{location_id}` | Get a specific location. |
| PUT | `/organizations/{org_id}/locations/{location_id}` | Update a location. |
| GET | `/organizations/{org_id}/overview` | Consolidated overview: location count, subscription status. |
| GET | `/organizations/{org_id}/regions` | List all regions for the organization. |
| POST | `/organizations/{org_id}/regions` | Create a region (franchise area) for the organization. |
| DELETE | `/organizations/{org_id}/regions/{region_id}` | Delete a region (un-assigns all locations from it). |
| PUT | `/organizations/{org_id}/regions/{region_id}` | Update a region. |
| GET | `/organizations/{org_id}/users` |  |
| POST | `/organizations/{org_id}/users` | Invite a teammate. They receive a one-time link (7 days) to set their own password. |
| POST | `/organizations/{org_id}/users/{user_id}/deactivate` |  |
| PUT | `/organizations/{org_id}/users/{user_id}/locations` | Restrict a manager/staff user to specific locations. An empty list restores org-wide access. |
| PUT | `/organizations/{org_id}/users/{user_id}/role` |  |

## payments

| Method | Path | Description |
|---|---|---|
| POST | `/payments/create-order` | The Razorpay flow accepted client-supplied amounts and plans. Billing now uses PayPal with staff confirmation. |
| GET | `/payments/history` | Return past payments for the current user's organisation. |
| POST | `/payments/verify-payment` | The Razorpay flow accepted client-supplied amounts and plans. Billing now uses PayPal with staff confirmation. |

## pos_integrations

| Method | Path | Description |
|---|---|---|
| GET | `/pos-integrations/` |  |
| GET | `/pos-integrations/providers` |  |
| GET | `/pos-integrations/square/authorize` |  |
| GET | `/pos-integrations/square/callback` |  |
| DELETE | `/pos-integrations/{connection_id}` |  |
| PUT | `/pos-integrations/{connection_id}` |  |
| GET | `/pos-integrations/{connection_id}/logs` |  |
| GET | `/pos-integrations/{connection_id}/square-locations` |  |
| POST | `/pos-integrations/{connection_id}/sync` |  |

## predictions

| Method | Path | Description |
|---|---|---|
| POST | `/predictions/` | Generate demand prediction for a specific meal. |
| POST | `/predictions/retrain` | Retrain the ML model on the organisation's real meal-log data. |
| GET | `/predictions/upcoming` | Generate predictions for all three meals tomorrow. |

## prep

| Method | Path | Description |
|---|---|---|
| GET | `/prep/plan` |  |
| POST | `/prep/plan/generate` |  |
| GET | `/prep/requirements` |  |
| PATCH | `/prep/tasks/{task_id}` |  |

## privacy

| Method | Path | Description |
|---|---|---|
| POST | `/privacy/delete-account` |  |
| GET | `/privacy/export` |  |
| PUT | `/privacy/retention` |  |
| POST | `/privacy/retention/apply` |  |

## purchasing

| Method | Path | Description |
|---|---|---|
| GET | `/purchasing/recommendations` |  |

## quick-entry

| Method | Path | Description |
|---|---|---|
| POST | `/quick-entry/` | Fast data entry: record expected/actual customers and get prep recommendation. |
| GET | `/quick-entry/today/{location_id}` | Get quick summary for today at a location. |

## roi

| Method | Path | Description |
|---|---|---|
| GET | `/roi/baseline` |  |
| POST | `/roi/baseline` |  |
| GET | `/roi/monthly-breakdown` |  |
| GET | `/roi/report.csv` |  |
| GET | `/roi/report.html` | Printable report (use the browser's Print → Save as PDF). |
| GET | `/roi/summary` |  |

## stock

| Method | Path | Description |
|---|---|---|
| GET | `/stock/alerts` |  |
| GET | `/stock/movements` |  |
| POST | `/stock/movements` |  |
| GET | `/stock/purchases/summary` |  |
| GET | `/stock/valuation` |  |

## subscriptions

| Method | Path | Description |
|---|---|---|
| GET | `/subscriptions/admin/metrics` | Platform-wide metrics. Only for FoodSavo staff listed in PLATFORM_ADMIN_EMAILS. |
| POST | `/subscriptions/cancel` | Cancel subscription. |
| GET | `/subscriptions/current` | Get current user's organization subscription. |
| GET | `/subscriptions/current/features` | Get available features and limits for current user's subscription. |
| GET | `/subscriptions/current/status` | Get subscription status and trial info. |
| GET | `/subscriptions/plans` | Current plans (prices in USD cents per location). Legacy plans stay in the DB for old subscribers. |
| POST | `/subscriptions/upgrade` | Plan changes never mark an account as paid here. With PayPal configured, customers use |

## system

| Method | Path | Description |
|---|---|---|
| GET | `/` |  |
| GET | `/health` |  |
| GET | `/healthz` |  |

## waste

| Method | Path | Description |
|---|---|---|
| GET | `/waste/` | List waste records for the organization. |
| POST | `/waste/` | Record a waste event. |
| GET | `/waste/summary` | Waste summary: total lbs, total cost, breakdown by reason and item. |
| DELETE | `/waste/{record_id}` | Delete a waste record (e.g., entered in error). |
