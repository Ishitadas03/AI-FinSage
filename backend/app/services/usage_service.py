"""
Usage Metering and Plan Quota Enforcement Service (Phase C6).
"""
from datetime import datetime, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.plans import PlanLimits, get_plan_limits
from app.models.account import Account
from app.models.organization import Membership
from app.models.subscription import Subscription
from app.models.usage_meter import UsageMeter


class UsageService:
    @staticmethod
    def current_period_key() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    @staticmethod
    def get_effective_plan(db: Session, organization_id: uuid.UUID) -> tuple[str, PlanLimits]:
        sub = db.query(Subscription).filter(Subscription.organization_id == organization_id).first()
        if sub is None:
            return "free", get_plan_limits("free")
        if sub.status in ("active", "trialing"):
            return sub.plan, get_plan_limits(sub.plan)
        return "free", get_plan_limits("free")

    @staticmethod
    def get_usage_summary(db: Session, organization_id: uuid.UUID) -> dict:
        plan, limits = UsageService.get_effective_plan(db, organization_id)
        period = UsageService.current_period_key()
        meters = (
            db.query(UsageMeter)
            .filter(UsageMeter.organization_id == organization_id, UsageMeter.period_key == period)
            .all()
        )
        meter_map = {m.metric: m.count for m in meters}
        accounts_count = (
            db.query(Account)
            .join(Membership, Membership.user_id == Account.user_id)
            .filter(Membership.organization_id == organization_id)
            .distinct()
            .count()
        )
        members_count = db.query(Membership).filter(Membership.organization_id == organization_id).count()
        return {
            "organization_id": organization_id,
            "plan": plan,
            "period": period,
            "limits": {
                "max_accounts": limits.max_accounts,
                "max_members": limits.max_members,
                "monthly_imports": limits.monthly_imports,
                "monthly_copilot_messages": limits.monthly_copilot_messages,
            },
            "usage": {
                "accounts": accounts_count,
                "members": members_count,
                "bank_import": meter_map.get("bank_import", 0),
                "copilot_chat": meter_map.get("copilot_chat", 0),
            },
        }

    @staticmethod
    def check_member_quota(db: Session, organization_id: uuid.UUID) -> None:
        plan, limits = UsageService.get_effective_plan(db, organization_id)
        current = db.query(Membership).filter(Membership.organization_id == organization_id).count()
        if current >= limits.max_members:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=f"Member limit ({limits.max_members}) reached for '{plan}' plan. Upgrade to add more members.",
            )

    @staticmethod
    def check_account_quota(db: Session, organization_id: uuid.UUID, user_id: uuid.UUID) -> None:
        plan, limits = UsageService.get_effective_plan(db, organization_id)
        current = db.query(Account).filter(Account.user_id == user_id).count()
        if current >= limits.max_accounts:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=f"Account limit ({limits.max_accounts}) reached for '{plan}' plan. Upgrade to add more accounts.",
            )

    @staticmethod
    def check_and_increment_monthly_quota(
        db: Session,
        organization_id: uuid.UUID,
        metric: str,
    ) -> int:
        plan, limits = UsageService.get_effective_plan(db, organization_id)
        max_allowed = (
            limits.monthly_imports
            if metric == "bank_import"
            else limits.monthly_copilot_messages
        )
        period = UsageService.current_period_key()
        now = datetime.now(timezone.utc)

        dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"
        insert_fn = sqlite_insert if dialect_name == "sqlite" else pg_insert
        stmt = (
            insert_fn(UsageMeter)
            .values(
                id=uuid.uuid4(),
                organization_id=organization_id,
                metric=metric,
                period_key=period,
                count=0,
                updated_at=now,
            )
            .on_conflict_do_nothing(index_elements=["organization_id", "metric", "period_key"])
        )
        db.execute(stmt)

        meter = (
            db.query(UsageMeter)
            .filter(
                UsageMeter.organization_id == organization_id,
                UsageMeter.metric == metric,
                UsageMeter.period_key == period,
            )
            .with_for_update()
            .first()
        )
        if meter.count >= max_allowed:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=f"Monthly {metric} quota ({max_allowed}) exceeded on '{plan}' plan. Upgrade to continue.",
            )
        meter.count += 1
        meter.updated_at = now
        db.flush()
        return meter.count
