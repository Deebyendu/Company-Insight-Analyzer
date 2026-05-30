from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.schemas.company import AnalyzeRequest, AnalyzeResponse
from app.services.extractor import analyze_many, analyze_website
from app.utils.validators import normalize_url

settings = get_settings()

app = FastAPI(
    title="Company Insight Analyzer API",
    version="1.0.0",
    description="Analyze company websites and return a structured company profile.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze(request: AnalyzeRequest):
    if not request.urls:
        raise HTTPException(status_code=400, detail="At least one URL is required.")

    normalized = [normalize_url(url) for url in request.urls if normalize_url(url)]
    if not normalized:
        raise HTTPException(status_code=400, detail="No valid URLs were provided.")

    results = analyze_many(normalized)
    return AnalyzeResponse(results=results)


@app.post("/analyze-one")
def analyze_one(payload: dict):
    url = normalize_url(str(payload.get("url", "")))
    if not url:
        raise HTTPException(status_code=400, detail="A valid URL is required.")
    return analyze_website(url).model_dump()
