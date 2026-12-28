"""
SaaS Plan Definitions and Quota Limits (Phase C3/C6).
"""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PlanLimits:
    name: str
    max_accounts: int
    max_members: int
    monthly_imports: int
    monthly_copilot_messages: int


PLAN_LIMITS: dict[str, PlanLimits] = {
    "free": PlanLimits(
        name="free",
        max_accounts=5,
        max_members=1,
        monthly_imports=5,
        monthly_copilot_messages=30,
    ),
    "pro": PlanLimits(
        name="pro",
        max_accounts=25,
        max_members=5,
        monthly_imports=50,
        monthly_copilot_messages=500,
    ),
    "business": PlanLimits(
        name="business",
        max_accounts=1000,
        max_members=50,
        monthly_imports=1000,
        monthly_copilot_messages=10000,
    ),
}


def get_plan_limits(plan: str) -> PlanLimits:
    return PLAN_LIMITS.get((plan or "free").lower(), PLAN_LIMITS["free"])
