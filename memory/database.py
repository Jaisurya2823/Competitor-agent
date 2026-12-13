"""
memory/database.py — SQLAlchemy async engine supporting both PostgreSQL and SQLite.
Automatically uses SQLite when no Postgres URL is configured.
"""
from __future__ import annotations
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, DateTime, JSON, Text, Enum as SAEnum
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from core.config import settings
import enum


class JobStatus(enum.Enum):
    PENDING   = "pending"
    RUNNING   = "running"
    COMPLETED = "completed"
    FAILED    = "failed"
    RETRYING  = "retrying"


class Base(DeclarativeBase):
    pass


class Job(Base):
    __tablename__ = "jobs"
    id               = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    target_company   = Column(String(255), nullable=False)
    query            = Column(Text, nullable=False)
    depth            = Column(String(20), nullable=False, default="standard")
    status           = Column(SAEnum(JobStatus), nullable=False, default=JobStatus.PENDING)
    retry_count      = Column(Integer, default=0)
    confidence_score = Column(Float, nullable=True)
    created_at       = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at       = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    completed_at     = Column(DateTime(timezone=True), nullable=True)
    error_message    = Column(Text, nullable=True)
    delivered_to     = Column(JSON, default=list)


class Report(Base):
    __tablename__ = "reports"
    id              = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id          = Column(String(36), nullable=False, index=True)
    target_company  = Column(String(255), nullable=False)
    report_data     = Column(JSON, nullable=False)
    quality_metrics = Column(JSON, nullable=True)
    pdf_path        = Column(String(500), nullable=True)
    created_at      = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id     = Column(String(36), nullable=False, index=True)
    event      = Column(String(100), nullable=False)
    details    = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


def _build_engine():
    """Build async engine — SQLite for dev/no-docker, Postgres for production."""
    url = settings.database_url
    if "sqlite" in url:
        # SQLite: no pool_size, needs check_same_thread=False
        return create_async_engine(
            url,
            echo=False,
            connect_args={"check_same_thread": False},
        )
    else:
        return create_async_engine(
            url,
            echo=False,
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,
        )


engine = _build_engine()

AsyncSessionFactory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db():
    async with AsyncSessionFactory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def create_tables() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
