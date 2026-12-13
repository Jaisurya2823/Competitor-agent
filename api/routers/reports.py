"""api/routers/reports.py — GET /reports, GET /reports/{id}"""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from api.schemas import ReportResponse
from memory.database import get_db, Report

router = APIRouter()


@router.get("/reports", response_model=list[ReportResponse])
async def list_reports(
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Report).order_by(Report.created_at.desc()).limit(limit).offset(offset)
    )
    reports = result.scalars().all()
    return [
        ReportResponse(
            id=r.id, job_id=r.job_id, target_company=r.target_company,
            report_data=r.report_data, quality_metrics=r.quality_metrics,
            pdf_path=r.pdf_path, created_at=r.created_at,
        )
        for r in reports
    ]


@router.get("/reports/{report_id}", response_model=ReportResponse)
async def get_report(report_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Report).where(Report.id == report_id))
    r = result.scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Report not found")
    return ReportResponse(
        id=r.id, job_id=r.job_id, target_company=r.target_company,
        report_data=r.report_data, quality_metrics=r.quality_metrics,
        pdf_path=r.pdf_path, created_at=r.created_at,
    )
