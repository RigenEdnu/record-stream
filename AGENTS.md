# AGENTS.md

## Current Repository Status

Implementasi fitur `001-kick-stream-recorder` (Phase 1-6) telah tersedia di `src/record_stream/` dengan test offline `pytest` di `tests/`.

## Project Overview

- Nama repositori: `record_stream`
- Stack: Python 3.11+, FastAPI, Uvicorn, Pydantic, httpx, UI statis HTML/CSS/Vanilla JS, subprocess `streamlink` dan `ffmpeg`.
- Struktur utama:
  - `pyproject.toml` - manifest paket dan konfigurasi `pytest`
  - `.env.example` - template variabel environment runtime
  - `src/record_stream/main.py` - entrypoint Uvicorn
  - `src/record_stream/core/` - config, models, validators, logging_setup, state_store, coordinator, monitor, queue_runner, recordings
  - `src/record_stream/adapters/` - `kick_client.py`, `m3u8_parser.py`, `process_runner.py`
  - `src/record_stream/web/` - `app.py`, `auth.py`, `routes.py`, dan `static/` (`index.html`, `styles.css`, `app.js`)
  - `tests/unit/` dan `tests/integration/` - test offline tanpa jaringan
  - `.specify/` dan `specs/001-kick-stream-recorder/` - artefak Spec Kit

## Verified Commands

- Install environment & dependensi:
  `uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]"`
- Jalankan seluruh test offline:
  `.venv/bin/pytest -q`
- Validasi kompilasi bytecode:
  `.venv/bin/python -m compileall src tests`
- Jalankan server lokal:
  `.venv/bin/uvicorn record_stream.web.app:app --host 127.0.0.1 --port 8000`
- Cek status dan branch Git:
  `git status && git branch -a`
- Validasi sintaks skrip bash Spec Kit:
  `bash -n .specify/scripts/bash/*.sh`

## Development Workflow

- **Branching:**
  - `main`: branch stabil / rilis. Jangan commit langsung untuk pekerjaan fitur.
  - `dev`: branch pengembangan aktif (HEAD saat ini).
  - Saat perubahan di `dev` siap naik:
    `git checkout main && git merge dev`
- **Spec-Driven Development (Spec Kit):**
  - Alur di `.specify/workflows/speckit/workflow.yml`: `specify` -> `review-spec` -> `plan` -> `review-plan` -> `tasks` -> `implement`.

## Repository Rules & Boundaries

- Jangan track `.hermes/`, `.venv/`, `data/`, `recordings/`, atau `.env` ke Git.
- Jangan commit state lokal Spec Kit yang sudah di-ignore di `.specify/.gitignore`.
- Ubah file secara minimal sesuai scope tugas. Jalankan verifikasi yang relevan sebelum melaporkan selesai.
- Perbarui `AGENTS.md` secara berkala setiap ada perubahan struktur, perintah, konfigurasi, atau penambahan fitur baru.

## Commit & Merge Guidelines

- Gunakan pesan commit ringkas berformat conventional commits (contoh: `chore: ...`, `feat: ...`, `fix: ...`, `docs: ...`).
- Commit pekerjaan baru di branch `dev`.
- Pastikan working tree bersih dan verifikasi yang relevan lulus sebelum merge `dev` ke `main`.
