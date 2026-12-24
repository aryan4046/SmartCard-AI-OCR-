# SmartCard AI

AI-powered multilingual visiting card scanner and contact management application with automatic **Master Excel** synchronization.

## Features
- **Front & Back Card Scanning** — Real WebRTC camera scanner (`getUserMedia`) for mobile and desktop, plus image upload fallback.
- **Multilingual OCR & AI Extraction** — Supports **English, Gujarati (ગુજરાતી), and Hindi (हिन्दी)** using OpenAI Vision (`gpt-4o-mini`) + optional local **PaddleOCR / EasyOCR**, plus an offline Indian visiting card heuristic parser.
- **Structured Fields Extracted** — Person Name, Designation, Company Name, Mobile Number, Alternate Phone, Email, Website, Complete Address, Industry, GSTIN, Social Links (LinkedIn, Instagram, Facebook, Twitter/X, WhatsApp, YouTube), and Scan Date.
- **Review, Edit & Verify** — Full review screen before saving, plus live **Duplicate Detection** (email, phone normalization, fuzzy name + company matching).
- **Automatic Master Excel Sync** — Built with **OpenPyXL**. Every saved, edited, or deleted contact automatically updates the workspace's styled master `.xlsx` workbook containing 3 sheets: `Contacts`, `Summary`, and `Companies`.
- **Contact Management** — Search, filters (company, industry, language, GSTIN), sorting, table/card grid toggle, bulk delete, and company-wise contact grouping.
- **Dashboard Analytics** — KPIs, 14-day scan trend, industry breakdown, language distribution, recent scans, and quick Excel download.
- **Multi-User Workspaces** — Isolated accounts with JWT authentication, PBKDF2-SHA256 password hashing, private card images, and separate master Excel files.

## Quick Start (Local)

### 1. Backend (FastAPI)
```powershell
cd backend
copy .env.example .env
# Optional: Add your OPENAI_API_KEY inside backend/.env for Vision AI extraction
python -m uvicorn app.main:app --reload --port 8000
```
API docs are available at `http://127.0.0.1:8000/docs`.

### 2. Frontend (React + TypeScript + Tailwind CSS)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

Or run both with one command on Windows:
```powershell
.\start.ps1
```

## Database (PostgreSQL & SQLite)
- Out-of-the-box locally, SmartCard AI runs on **SQLite** (`backend/data/smartcard.db`) with zero setup.
- For **PostgreSQL** production deployments, set `DATABASE_URL` in `backend/.env`:
  ```env
  DATABASE_URL=postgresql://smartcard:smartcard_password@localhost:5432/smartcard_ai
  ```
  or launch PostgreSQL + backend with Docker Compose:
  ```powershell
  docker compose up -d
  ```

## Enabling OCR & AI Extraction
- **Recommended (Best for English, Gujarati & Hindi):** Set `OPENAI_API_KEY` in `backend/.env`. OpenAI Vision reads both front and back card images directly and returns structured JSON.
- **Optional Local Offline OCR:** Install `backend/requirements-ocr.txt` (`paddlepaddle` + `paddleocr` or `easyocr`). The backend auto-detects installed engines and reports their status under **Settings → System Engine Status**.
