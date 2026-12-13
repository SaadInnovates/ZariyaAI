# ADR-0011 — Split deployment (static frontend + app host + managed DB) and hosted data collection

- **Status:** Accepted direction (owner, 2026-11-28); provider choices finalised in Sprint 7 · **Date:** 2026-11-28
- **Amends:** ADR-0004 (scheduler), `docs/DEPLOYMENT.md` (single-VPS plan), Sprint 7 plan.

## Context
The owner has no VPS and does not want to keep a PC on for data collection. The one-time AMIS backfill was estimated
at ~29 h of polite requests. The owner chose a split deployment ("option 3") for the final MVP.

## Decision
1. **Deployment (Sprint 7):** React build on free static hosting (Vercel / Netlify / Cloudflare Pages);
   Django + FastAPI on an app host (to be chosen in Sprint 7 by RAM, sleep behaviour and cost); PostgreSQL on a
   managed service (candidate: Supabase, which also offers file storage). Exact providers and their *current* free
   limits are verified in Sprint 7 before use.
2. **Data collection without an always-on machine:** the daily incremental jobs (`ingest_amis --mode incremental`,
   `ingest_pbs`) run on a **GitHub Actions schedule** against the managed database. The in-process APScheduler
   (ADR-0004) stays available for local/VPS use but is not the production trigger, since free app hosts sleep.
3. **Raw zone** moves to object storage (e.g. Supabase Storage / R2 / B2) behind the existing `RawStore` interface,
   because app hosts have no persistent disk. Provenance rules are unchanged.
4. **Backfill scope for the MVP:** 2019-01-01 → today **daily**; 2008-01-01 → 2018-12-26 **weekly** (Wednesdays,
   `--step-days 7`, ~1,700 pages instead of ~12,000). Daily gaps in older years can be filled later with the same
   resumable command if analysis needs them. The backfill is one-time; afterwards only ~1 min/day of incremental
   collection runs.

## Consequences
- The PC is needed only until the one-time backfill finishes (2026-11-28 night).
- New work: an object-storage backend for `RawStore`, a GitHub Actions workflow with repository secrets, CORS/CSRF
  settings for a frontend on a different domain, and memory-conscious ML serving on the app host.
- Free tiers may sleep or pause inactive projects; daily jobs keep the database active, forecasts stay precomputed.

## Alternatives considered
- Single VPS with Docker Compose (original plan): simplest operations; no VPS available.
- Azure for Students / Oracle Always Free VM: still possible fallbacks for the app host.

## Revision 2026-12-02 (owner)
> **Superseded 2026-12-13 by ADR-0016:** the deployment has no always-on app server; jobs stay on GitHub Actions /
> Supabase cron and forecasts are made by a weekly GitHub Actions job.

Data collection stays on GitHub Actions + the Supabase `pg_cron` dispatcher **for development**. In the deployed
application (Sprint 7) **all background jobs — data collection (AMIS, PBS, weather) as well as forecasting/retraining —
run on the app server** as a scheduler process (`run_scheduler`, ADR-0004). At cut-over: disable the Supabase cron jobs
(`zariya-ingest-morning`, `zariya-ingest-evening`) so each job runs in one place only, and choose an app host that does
not sleep (or keep an external trigger) so scheduled jobs are not missed.
