# ADR-0002 — Runtime and version baseline

- **Status:** Accepted · **Date:** 2026-11-26

## Context
The dev machine has system Python 3.11.6 and a uv-managed Python 3.12.14. Resolving the planned dependency set
showed that some current releases need Python ≥ 3.12 (for example numpy 2.5.x and xgboost 3.4.x resolve on 3.12
but older versions are selected on 3.11). Production containers should match development exactly. Django's
latest release line (6.1.x) is not an LTS; 5.2 is the current LTS line.

## Decision
- **Python 3.12** for all project code (notebooks, pipelines, Django, FastAPI, AI), in development and in Docker
  images (`python:3.12-slim` family; exact tag pinned in Sprint 7).
- **uv** manages virtual environments and lockfiles (`uv.lock`). Each deployable service also gets a pinned
  requirements export for its Docker image.
- **Django 5.2 LTS** (+ DRF 3.18) for long-term support during and after the MVP.
- **Node 24** + npm for the frontend (pnpm is installed but npm keeps instructions simple).
- **Pin everything**; upgrade deliberately. Versions observed on 2026-11-26 are listed in PROGRESS.md.
- PyTorch is installed as **CPU-only** (no GPU on the dev machine; smaller Docker images).

## Consequences
- The user does not need to change their system Python; `uv` downloads and uses 3.12 for the project venv.
- Very recent major versions (pandas 3, Vite 8, TypeScript 7, Tailwind 4) may surface integration issues; we pin
  and fall back one minor version if an incompatibility is observed.

## Alternatives considered
- Python 3.11 (system): workable but older wheels for several packages and a version split from Docker.
- Django 6.1: newest features, but shorter support window than 5.2 LTS; no MVP feature requires it.
- conda: heavier, not installed; uv is already installed and fast.
