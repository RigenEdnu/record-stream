# record_stream

Dashboard pemantauan dan perekaman Kick.com (live & VOD) berbasis Python 3.11+, FastAPI, `streamlink`, dan `ffmpeg`, tanpa Playwright maupun frontend build step.

## Setup

Prasyarat: Python 3.11+, `streamlink`, `ffmpeg`.

```bash
uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
```

## Menjalankan

```bash
export APP_PIN="123456"        # opsional; kosong = mode terbuka lokal
export SAVE_FOLDER="./recordings"
export DATA_DIR="./data"
export CHECK_INTERVAL="45"

uvicorn record_stream.web.app:app --host 127.0.0.1 --port 8000
```

Buka `http://127.0.0.1:8000`.

## Variabel Environment

Lihat `.env.example`: `HOST`, `PORT`, `DATA_DIR`, `SAVE_FOLDER`, `LOG_FILE`, `CHECK_INTERVAL`, `MIN_FREE_DISK_GB`, `APP_PIN`, `APP_USER`, `APP_SECRET`, serta opsional auto-upload Internet Archive: `IA_ACCESS_KEY`, `IA_SECRET_KEY`, `IA_IDENTIFIER_PREFIX`, `IA_COLLECTION`, `IA_DELETE_AFTER_UPLOAD`.

Jika `IA_ACCESS_KEY` dan `IA_SECRET_KEY` diisi, setiap rekaman yang selesai (atau dihentikan manual dan sudah di-remux) otomatis di-upload ke Internet Archive di background via S3 API. Kosongkan keduanya untuk menonaktifkan auto-upload.

## Instalasi Otomatis VPS (Ubuntu/Debian + systemd)

```bash
curl -fsSL https://raw.githubusercontent.com/RigenEdnu/record-stream/main/install.sh | sudo bash
```

Opsional dengan override env (contoh langsung set PIN dan port):

```bash
curl -fsSL https://raw.githubusercontent.com/RigenEdnu/record-stream/main/install.sh | sudo APP_PIN="123456" PORT="8000" bash
```

Script `install.sh` akan memasang dependensi (`ffmpeg`, Python, `streamlink`), membuat user sistem `recordstream`, menyiapkan `.venv` dan `.env`, lalu mendaftarkan serta menjalankan service `systemd` `record-stream` secara otomatis saat boot.

## Pengujian Offline

```bash
.venv/bin/pytest -q
.venv/bin/python -m compileall src tests
```
