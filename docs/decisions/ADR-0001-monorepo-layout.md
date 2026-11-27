# ADR-0001 — Monorepo layout and deviations from the proposed tree

- **Status:** Accepted · **Date:** 2026-11-26

## Context
The project brief proposes a monorepo tree. Some parts of it are normally produced by generators
(`django-admin startproject`, `npm create vite`), and some root files (Makefile, docker-compose.yml) would be
unverifiable placeholders on Day 1. The brief also refers to both `docs/DECISIONS.md` and `docs/decisions/`.

## Decision
1. Use the proposed tree, located at `C:\Users\<you>\Dev\ZariyaAI\Zariya`.
2. **Generator-owned content is created by the generator in the sprint that needs it**, not hand-written now:
   `backend/django_core/manage.py` + `config/` (Sprint 2/5, `django-admin startproject config`) and
   `frontend/src`, `frontend/public`, `frontend/package.json` (Sprint 5, `npm create vite`).
   (`frontend/.gitkeep` must be removed before running the Vite scaffolder, which expects an empty folder.)
3. `docker-compose.yml` is created in Sprint 2 (PostgreSQL first) and grows from there; the `Makefile` is added
   in Sprint 7 for Linux/VPS operations only — `make` is not installed on the Windows dev machine, so all dev
   commands are documented for PowerShell and CMD.
4. `pipelines/pyspark/` is not created unless the PySpark experiment justifies reusable Spark jobs.
5. `docs/DECISIONS.md` is the ADR index; individual ADRs live in `docs/decisions/`.
6. Empty directories are kept in Git with `.gitkeep`; contents of `data/` and `artifacts/` are gitignored
   (only `.gitkeep` and README files are tracked).

## Consequences
- Every file in the repo is real and verified when added; no placeholder code.
- The tree shown on Day 1 lacks the generator-owned files; this is intentional and tracked in SPRINT_PLAN.md.

## Alternatives considered
- Hand-writing Django/Vite skeletons now: rejected — duplicates generator output and risks version mismatch.
- Shipping a Makefile for Windows: rejected — requires installing `make`; PowerShell commands are simpler.
