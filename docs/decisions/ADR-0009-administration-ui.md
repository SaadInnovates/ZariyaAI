# ADR-0009 — Administration: Django Admin for management, React overview for monitoring

- **Status:** Accepted · **Date:** 2026-11-27 (owner: "whatever is better, but also better for the app")

## Context
The app needs commodity, market, source and alias management plus monitoring of ingestion and models. Building
full CRUD screens in React for every entity would cost several days of the 18-day budget and duplicate what
Django Admin already does securely (auth, permissions, validation, audit history).

## Decision
- **Django Admin** (`/admin`, staff only) is the management tool: commodities and aliases, units and conversions,
  cities, markets and aliases, data sources and freshness thresholds, model versions (with a guarded "promote"
  action), and read-only views of ingestion runs and issues. Customised with list filters, search, inline aliases
  and read-only provenance fields.
- **React "Admin" page** (staff only, read-only) is the in-app overview: source freshness, latest ingestion runs
  and errors, unmapped names waiting for an alias, current production model, with deep links into Django Admin
  for edits.
- Public users never see admin features; all write operations go through Django Admin.

## Consequences
- Saves several days of CRUD work while still giving the app an integrated admin experience.
- Two admin surfaces: management in Django Admin, monitoring in React. The React page links into Django Admin, so
  users move between them in one click.

## Alternatives considered
- Full custom React admin: best visual consistency, too costly for the MVP; can replace parts later.
- Django Admin only: cheapest, but no in-app monitoring view for staff.
