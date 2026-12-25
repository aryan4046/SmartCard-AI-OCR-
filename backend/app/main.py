from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import config
from .ai_extractor import (
    get_gemini_model,
    get_groq_model,
    get_openai_model,
    is_gemini_configured,
    is_groq_configured,
    is_openai_configured,
)
from .config import CORS_ORIGINS
from .database import get_db_backend, init_db
from .ocr_service import detect_ocr_capabilities
from .routers import auth, contacts, dashboard, excel, scan


class AiKeyRequest(BaseModel):
    api_key: str
    model: str = "gpt-4o-mini"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="SmartCard AI API",
    description="AI-powered multilingual visiting card scanner, contact manager, and auto-syncing master Excel backend.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(scan.router)
app.include_router(contacts.router)
app.include_router(excel.router)
app.include_router(dashboard.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": "SmartCard AI",
        "database": get_db_backend(),
        "ai": {
            "groq_configured": is_groq_configured(),
            "groq_model": get_groq_model(),
            "gemini_configured": is_gemini_configured(),
            "gemini_model": get_gemini_model(),
            "openai_configured": is_openai_configured(),
            "model": get_openai_model(),
        },
        "ocr": detect_ocr_capabilities(),
    }


@app.post("/api/settings/groq-key")
def save_groq_key(body: AiKeyRequest):
    """Save Groq API key (gsk_...) into backend/.env and activate immediately without restart."""
    key = body.api_key.strip()
    model = (body.model or "qwen/qwen3.8-27b").strip()
    if not key.startswith("gsk_"):
        raise HTTPException(status_code=400, detail="Groq API keys start with 'gsk_'. Get one free at console.groq.com/keys.")

    os.environ["GROQ_API_KEY"] = key
    os.environ["GROQ_MODEL"] = model
    config.GROQ_API_KEY = key
    config.GROQ_MODEL = model
    _upsert_env_vars({"GROQ_API_KEY": key, "GROQ_MODEL": model})
    return {"status": "saved", "groq_configured": True, "model": model}


def _upsert_env_vars(updates: dict[str, str]) -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        replaced = False
        for k, v in updates.items():
            if line.startswith(f"{k}="):
                new_lines.append(f"{k}={v}")
                seen.add(k)
                replaced = True
                break
        if not replaced:
            new_lines.append(line)
    for k, v in updates.items():
        if k not in seen:
            new_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


@app.post("/api/settings/gemini-key")
def save_gemini_key(body: AiKeyRequest):
    """Save Google Gemini API key into backend/.env and activate immediately without restart."""
    key = body.api_key.strip()
    model = (body.model or "gemini-2.5-flash").strip()
    if not key or len(key) < 15:
        raise HTTPException(status_code=400, detail="Please enter a valid Google Gemini API key.")

    os.environ["GEMINI_API_KEY"] = key
    os.environ["GEMINI_MODEL"] = model
    config.GEMINI_API_KEY = key
    config.GEMINI_MODEL = model
    _upsert_env_vars({"GEMINI_API_KEY": key, "GEMINI_MODEL": model})
    return {"status": "saved", "gemini_configured": True, "model": model}


@app.post("/api/settings/ai-key")
def save_ai_key(body: AiKeyRequest):
    """Save OpenAI API key into backend/.env and activate immediately without restart."""
    key = body.api_key.strip()
    model = (body.model or "gpt-4o-mini").strip()
    if not key or len(key) < 16:
        raise HTTPException(status_code=400, detail="Please enter a valid OpenAI API key.")

    os.environ["OPENAI_API_KEY"] = key
    os.environ["OPENAI_MODEL"] = model
    config.OPENAI_API_KEY = key
    config.OPENAI_MODEL = model

    env_path = Path(__file__).resolve().parent.parent / ".env"
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    updated_key = False
    updated_model = False
    new_lines: list[str] = []
    for line in lines:
        if line.startswith("OPENAI_API_KEY="):
            new_lines.append(f"OPENAI_API_KEY={key}")
            updated_key = True
        elif line.startswith("OPENAI_MODEL="):
            new_lines.append(f"OPENAI_MODEL={model}")
            updated_model = True
        else:
            new_lines.append(line)
    if not updated_key:
        new_lines.append(f"OPENAI_API_KEY={key}")
    if not updated_model:
        new_lines.append(f"OPENAI_MODEL={model}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    return {"status": "saved", "openai_configured": True, "model": model}


@app.get("/")
def root():
    return {
        "name": "SmartCard AI API",
        "docs": "/docs",
        "health": "/api/health",
    }
