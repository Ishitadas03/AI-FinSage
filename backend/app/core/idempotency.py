"""
Database-backed Request Idempotency Helper.

Implements atomic Idempotency-Key acquisition via INSERT ... ON CONFLICT DO NOTHING
followed by SELECT ... FOR UPDATE, preventing duplicate financial mutations on retries
and rejecting key reuse with a mismatched request payload.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any, Dict, Optional
import uuid

from fastapi import HTTPException, status
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.idempotency_record import IdempotencyRecord


@dataclass(slots=True)
class IdempotencyState:
    record: IdempotencyRecord
    replay_status: Optional[int] = None
    replay_body: Optional[Dict[str, Any]] = None

    @property
    def is_replay(self) -> bool:
        return self.replay_status is not None


def compute_request_hash(payload: BaseModel | Dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 hash of a request payload."""
    if isinstance(payload, BaseModel):
        raw_dict = payload.model_dump(mode="json")
    else:
        raw_dict = jsonable_encoder(payload)
    canonical = json.dumps(raw_dict, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _build_insert_on_conflict_nothing(
    db: Session,
    *,
    record_id: uuid.UUID,
    user_id: uuid.UUID,
    scope: str,
    key: str,
    request_hash: str,
    now: datetime,
    expires_at: datetime,
):
    dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"
    insert_fn = sqlite_insert if dialect_name == "sqlite" else pg_insert
    return (
        insert_fn(IdempotencyRecord)
        .values(
            id=record_id,
            user_id=user_id,
            scope=scope,
            key=key,
            request_hash=request_hash,
            status="processing",
            created_at=now,
            expires_at=expires_at,
        )
        .on_conflict_do_nothing(index_elements=["scope", "user_id", "key"])
        .returning(IdempotencyRecord.id)
    )


def acquire_idempotency(
    db: Session,
    *,
    user_id: uuid.UUID,
    scope: str,
    key: str,
    request_hash: str,
    ttl_hours: int = 24,
) -> IdempotencyState:
    """
    Acquire an idempotency lock for (scope, user_id, key).
    - New key: inserts a 'processing' row and returns IdempotencyState(record=...).
    - Existing completed key with matching hash: returns replay_status + replay_body.
    - Existing key with mismatched hash: raises 409 Conflict.
    - Existing 'processing' key: raises 409 Conflict.
    """
    cleaned_key = key.strip()
    if not cleaned_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header cannot be empty.",
        )

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=ttl_hours)
    new_id = uuid.uuid4()

    stmt = _build_insert_on_conflict_nothing(
        db,
        record_id=new_id,
        user_id=user_id,
        scope=scope,
        key=cleaned_key,
        request_hash=request_hash,
        now=now,
        expires_at=expires_at,
    )
    created_id = db.scalar(stmt)
    if created_id is not None:
        record = db.get(IdempotencyRecord, created_id)
        if record is None:
            raise RuntimeError("Newly created idempotency record could not be loaded.")
        return IdempotencyState(record=record)

    record = db.scalar(
        select(IdempotencyRecord)
        .where(
            IdempotencyRecord.scope == scope,
            IdempotencyRecord.user_id == user_id,
            IdempotencyRecord.key == cleaned_key,
        )
        .with_for_update()
    )
    if record is None:
        raise RuntimeError("Idempotency record disappeared after conflict.")

    if record.expires_at is not None:
        exp = record.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < now:
            record.request_hash = request_hash
            record.status = "processing"
            record.response_status = None
            record.response_body = None
            record.created_at = now
            record.expires_at = expires_at
            return IdempotencyState(record=record)

    if record.request_hash != request_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key was already used with a different request payload.",
        )

    if (
        record.status == "completed"
        and record.response_status is not None
        and record.response_body is not None
    ):
        return IdempotencyState(
            record=record,
            replay_status=record.response_status,
            replay_body=record.response_body,
        )

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="A request with this Idempotency-Key is currently in progress.",
    )


def complete_idempotency(
    db: Session,
    record: IdempotencyRecord,
    *,
    status_code: int,
    response_body: Any,
    commit: bool = True,
) -> None:
    """Mark an idempotency record completed and persist its serialized response."""
    record.status = "completed"
    record.response_status = status_code
    record.response_body = jsonable_encoder(response_body)
    if commit:
        db.commit()
    else:
        db.flush()
