"""
Arq Background Worker & Cron Scheduler (Phase C5/C7).

Run in production/Docker with:
  arq app.worker.WorkerSettings
"""
import logging
import uuid

from arq import cron
from arq.connections import RedisSettings

from app.core.config import settings
from app.core.database import SessionLocal
from app.services.scheduler_service import SchedulerService

logger = logging.getLogger(__name__)


async def process_statement_upload_job(ctx: dict, upload_id: str) -> str:
    db = SessionLocal()
    try:
        upload = SchedulerService.process_statement_upload(db, uuid.UUID(upload_id))
        return upload.status
    finally:
        db.close()


async def run_scheduled_maintenance_job(ctx: dict) -> dict[str, int]:
    db = SessionLocal()
    try:
        return SchedulerService.run_all_scheduled(db)
    finally:
        db.close()


class WorkerSettings:
    functions = [process_statement_upload_job, run_scheduled_maintenance_job]
    cron_jobs = [cron(run_scheduled_maintenance_job, minute={0, 15, 30, 45})]
    redis_settings = RedisSettings.from_dsn(settings.REDIS_URL or "redis://localhost:6379/0")
    max_jobs = 10
