from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_membership
from app.core.database import get_db
from app.models.organization import Membership
from app.models.portfolio_holding import PortfolioHolding

router = APIRouter(prefix="/market", tags=["Market & Portfolio"])


class HoldingCreate(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=40)
    name: str = Field(..., min_length=1, max_length=200)
    asset_class: str = Field(default="Stocks", max_length=50)
    quantity: Decimal = Field(..., gt=0)
    avg_buy_price: Decimal = Field(..., ge=0)
    current_price: Decimal = Field(..., ge=0)
    previous_close_price: Optional[Decimal] = Field(default=None, ge=0)
    notes: Optional[str] = None


class HoldingUpdate(BaseModel):
    symbol: Optional[str] = Field(default=None, min_length=1, max_length=40)
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    asset_class: Optional[str] = Field(default=None, max_length=50)
    quantity: Optional[Decimal] = Field(default=None, gt=0)
    avg_buy_price: Optional[Decimal] = Field(default=None, ge=0)
    current_price: Optional[Decimal] = Field(default=None, ge=0)
    previous_close_price: Optional[Decimal] = Field(default=None, ge=0)
    notes: Optional[str] = None


class HoldingResponse(BaseModel):
    id: uuid.UUID
    symbol: str
    name: str
    asset_class: str
    quantity: float
    avg_buy_price: float
    current_price: float
    previous_close_price: Optional[float] = None
    invested_value: float
    current_value: float
    pnl: float
    pnl_percent: float
    day_change: float
    notes: Optional[str] = None


class AllocationSlice(BaseModel):
    name: str
    value: float
    percentage: float


class PortfolioSummaryResponse(BaseModel):
    holdings: List[HoldingResponse]
    total_invested: float
    total_value: float
    total_pnl: float
    total_pnl_percent: float
    day_change: float
    day_change_percent: float
    allocation: List[AllocationSlice]


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _serialize_holding(h: PortfolioHolding) -> HoldingResponse:
    qty = Decimal(str(h.quantity))
    avg = Decimal(str(h.avg_buy_price))
    curr = Decimal(str(h.current_price))
    prev = Decimal(str(h.previous_close_price)) if h.previous_close_price is not None else curr

    invested = _q2(qty * avg)
    value = _q2(qty * curr)
    pnl = _q2(value - invested)
    pnl_pct = float(_q2((pnl / invested) * Decimal("100"))) if invested > 0 else 0.0
    day_chg = _q2(qty * (curr - prev))

    return HoldingResponse(
        id=h.id,
        symbol=h.symbol,
        name=h.name,
        asset_class=h.asset_class,
        quantity=float(qty),
        avg_buy_price=float(avg),
        current_price=float(curr),
        previous_close_price=float(prev) if h.previous_close_price is not None else None,
        invested_value=float(invested),
        current_value=float(value),
        pnl=float(pnl),
        pnl_percent=pnl_pct,
        day_change=float(day_chg),
        notes=h.notes,
    )


@router.get("/holdings", response_model=PortfolioSummaryResponse)
def list_holdings(
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(PortfolioHolding)
        .filter(PortfolioHolding.organization_id == membership.organization_id)
        .order_by(PortfolioHolding.created_at.desc())
        .all()
    )
    items = [_serialize_holding(r) for r in rows]
    total_invested = sum((Decimal(str(i.invested_value)) for i in items), Decimal("0.00"))
    total_value = sum((Decimal(str(i.current_value)) for i in items), Decimal("0.00"))
    total_pnl = _q2(total_value - total_invested)
    total_pnl_pct = (
        float(_q2((total_pnl / total_invested) * Decimal("100")))
        if total_invested > 0
        else 0.0
    )
    day_change = sum((Decimal(str(i.day_change)) for i in items), Decimal("0.00"))
    prev_total = total_value - day_change
    day_change_pct = (
        float(_q2((day_change / prev_total) * Decimal("100")))
        if prev_total > 0
        else 0.0
    )

    by_class: dict[str, Decimal] = {}
    for item in items:
        by_class[item.asset_class] = by_class.get(item.asset_class, Decimal("0.00")) + Decimal(str(item.current_value))

    allocation = [
        AllocationSlice(
            name=cls,
            value=float(_q2(val)),
            percentage=float(_q2((val / total_value) * Decimal("100"))) if total_value > 0 else 0.0,
        )
        for cls, val in sorted(by_class.items(), key=lambda kv: kv[1], reverse=True)
    ]

    return PortfolioSummaryResponse(
        holdings=items,
        total_invested=float(_q2(total_invested)),
        total_value=float(_q2(total_value)),
        total_pnl=float(total_pnl),
        total_pnl_percent=total_pnl_pct,
        day_change=float(_q2(day_change)),
        day_change_percent=day_change_pct,
        allocation=allocation,
    )


@router.post("/holdings", response_model=HoldingResponse, status_code=status.HTTP_201_CREATED)
def create_holding(
    payload: HoldingCreate,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    holding = PortfolioHolding(
        user_id=membership.user_id,
        organization_id=membership.organization_id,
        symbol=payload.symbol.strip().upper(),
        name=payload.name.strip(),
        asset_class=payload.asset_class.strip() or "Stocks",
        quantity=payload.quantity,
        avg_buy_price=payload.avg_buy_price,
        current_price=payload.current_price,
        previous_close_price=payload.previous_close_price,
        notes=payload.notes,
    )
    db.add(holding)
    db.commit()
    db.refresh(holding)
    return _serialize_holding(holding)


@router.patch("/holdings/{holding_id}", response_model=HoldingResponse)
def update_holding(
    holding_id: uuid.UUID,
    payload: HoldingUpdate,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    holding = (
        db.query(PortfolioHolding)
        .filter(
            PortfolioHolding.id == holding_id,
            PortfolioHolding.organization_id == membership.organization_id,
        )
        .first()
    )
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found.")

    update_data = payload.model_dump(exclude_unset=True)
    if "symbol" in update_data and update_data["symbol"]:
        update_data["symbol"] = update_data["symbol"].strip().upper()
    if "name" in update_data and update_data["name"]:
        update_data["name"] = update_data["name"].strip()

    for field, value in update_data.items():
        setattr(holding, field, value)

    db.commit()
    db.refresh(holding)
    return _serialize_holding(holding)


@router.delete("/holdings/{holding_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_holding(
    holding_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    holding = (
        db.query(PortfolioHolding)
        .filter(
            PortfolioHolding.id == holding_id,
            PortfolioHolding.organization_id == membership.organization_id,
        )
        .first()
    )
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found.")

    db.delete(holding)
    db.commit()
    return None
