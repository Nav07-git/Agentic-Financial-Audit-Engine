"""FastAPI application exposing the Buy or Wait? financial engine."""
from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

# Ensure code root is in path
CODE_ROOT = Path(__file__).resolve().parent.parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from agent_tools import extract_receipt_amount
from ai.llm_client import get_llm_config, is_ollama_available
from api.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    DemoProfileDTO,
    ForecastResponse,
    HealthResponse,
    UpcomingTransactionDTO,
)
from api.service import (
    get_demo_scenarios,
    get_forecast_for_user,
    get_upcoming_transactions,
    run_analysis,
)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Buy or Wait? — Financial Advisor API",
        description="REST API exposing the deterministic 90-day cashflow forecast and affordability decision engine.",
        version="1.0.0",
    )

    # Local development CORS policy
    origins = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        cfg = get_llm_config()
        ollama_ok = is_ollama_available(cfg["ollama_url"])
        active_model = cfg["ollama_model"] if cfg["provider"] == "ollama" else cfg["openai_model"]
        return HealthResponse(
            status="ok",
            engine="Buy or Wait? LLM-Powered Financial Engine",
            version="1.0.0",
            modes=["llm_ollama", "llm_openai", "llm_multimodal"],
            has_llm_key=cfg["openai_key_set"],
            ollama_available=ollama_ok,
            llm_provider=cfg["provider"],
            llm_model=active_model,
        )

    @app.post("/api/analyze", response_model=AnalyzeResponse)
    def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
        try:
            return run_analysis(request)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/forecast", response_model=ForecastResponse)
    def forecast(
        user_id: str = Query("demo_maya", description="User ID to forecast"),
    ) -> ForecastResponse:
        try:
            return get_forecast_for_user(user_id)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/transactions/upcoming", response_model=list[UpcomingTransactionDTO])
    def upcoming_transactions(
        user_id: str = Query("demo_maya", description="User ID"),
    ) -> list[UpcomingTransactionDTO]:
        try:
            return get_upcoming_transactions(user_id)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/demo-profiles", response_model=list[DemoProfileDTO])
    def demo_profiles() -> list[DemoProfileDTO]:
        return get_demo_scenarios()

    @app.post("/api/receipts/upload")
    async def upload_receipt(
        file: UploadFile = File(...),
    ) -> dict[str, Any]:
        # Validate MIME type
        allowed_types = {"image/png", "image/jpeg", "image/jpg", "image/webp"}
        if file.content_type not in allowed_types:
            raise HTTPException(
                status_code=415,
                detail=f"Unsupported file type '{file.content_type}'. Must be PNG, JPEG, or WebP.",
            )

        # Validate file size (max 5 MB)
        contents = await file.read()
        if len(contents) > 5 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="File too large. Maximum size is 5MB.")

        # Save to temp scratch dir
        scratch_dir = CODE_ROOT.parent / "scratch"
        scratch_dir.mkdir(parents=True, exist_ok=True)
        temp_path = scratch_dir / f"upload_{file.filename}"
        temp_path.write_bytes(contents)

        extracted = extract_receipt_amount(temp_path)

        return {
            "filename": file.filename,
            "size_bytes": len(contents),
            "status": "extracted" if extracted is not None else "unresolved_review_needed",
            "extracted_amount": extracted,
            "requires_user_confirmation": True,
            "message": (
                f"Extracted amount: ${extracted:.2f}. Please confirm this amount before submitting."
                if extracted is not None
                else "Automated extraction unavailable in offline mode. Please manually review or confirm receipt total."
            ),
        }

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("code.api.app:app", host="127.0.0.1", port=8000, reload=True)
