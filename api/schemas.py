"""api/schemas.py — Pydantic request/response models for the API."""
from __future__ import annotations
from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class AnalysisRequest(BaseModel):
    target_company: str = Field(..., min_length=1, max_length=200, description="Company to analyze")
    query: str = Field(
        default="Provide a comprehensive competitor analysis",
        max_length=1000,
    )
    depth: Literal["quick", "standard", "deep"] = Field(default="standard")


class JobResponse(BaseModel):
    job_id: str
    status: str
    target_company: str
    created_at: datetime
    message: str = "Analysis job queued"


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    target_company: str
    confidence_score: Optional[float] = None
    retry_count: int = 0
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    delivered_to: list[str] = []


class ReportResponse(BaseModel):
    id: str
    job_id: str
    target_company: str
    report_data: dict[str, Any]
    quality_metrics: Optional[dict[str, Any]] = None
    pdf_path: Optional[str] = None
    created_at: datetime


class HealthResponse(BaseModel):
    status: str
    version: str = "1.0.0"
    environment: str
