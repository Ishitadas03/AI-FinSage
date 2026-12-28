from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.services.scheduler_service import SchedulerService

router = APIRouter(prefix="/internal/cron", tags=["Internal Cron"])


@router.post("/run-scheduled", status_code=status.HTTP_200_OK)
def run_scheduled_jobs(
    authorization: str = Header(..., alias="Authorization"),
    db: Session = Depends(get_db),
):
    if not settings.CRON_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CRON_SECRET is not configured.",
        )
    expected = f"Bearer {settings.CRON_SECRET}"
    if authorization.strip() != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid cron authorization.")
    return SchedulerService.run_all_scheduled(db)
