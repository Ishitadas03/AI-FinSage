from fastapi import APIRouter
from app.api.v1.endpoints import (
    health,
    auth,
    webhooks,
    accounts,
    transactions,
    analytics,
    financial_health,
    loans,
    emi,
    debt_stress,
    goals,
    budgets,
    bank_statement_import,
    recurring_bills,
    notifications,
    copilot,
    reports,
    users,
    data_management,
    ledger,
    organizations,
    billing,
    cron,
    market,
    security,
    support,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(webhooks.router)
api_v1_router.include_router(accounts.router)
api_v1_router.include_router(transactions.router)
api_v1_router.include_router(loans.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(financial_health.router)
api_v1_router.include_router(emi.router)
api_v1_router.include_router(debt_stress.router)
api_v1_router.include_router(goals.router)
api_v1_router.include_router(budgets.router)
api_v1_router.include_router(bank_statement_import.router)
api_v1_router.include_router(recurring_bills.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(copilot.router, prefix="/copilot", tags=["copilot"])
api_v1_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_v1_router.include_router(users.router)
api_v1_router.include_router(data_management.router)
api_v1_router.include_router(ledger.router)
api_v1_router.include_router(organizations.router)
api_v1_router.include_router(billing.router)
api_v1_router.include_router(cron.router)
api_v1_router.include_router(market.router)
api_v1_router.include_router(security.router)
api_v1_router.include_router(support.router)


