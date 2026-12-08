from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import (
    AccountModel,
    AuthorizationModel,
    AuthorizationStatus,
    FundingModel,
    RefundModel,
)
from database.session import get_db
from schemas.accounts import BalanceResponse, TransactionItem, TransactionsResponse

router = APIRouter(prefix="/accounts")


def money(value: Decimal | None) -> str:
    if value is None:
        value = Decimal("0")
    return f"{value:.2f}"


async def get_account_or_404(session: AsyncSession, account_id: str) -> AccountModel:
    account = await session.get(AccountModel, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.get("/{account_id}/balance", response_model=BalanceResponse)
async def get_balance(account_id: str, session: AsyncSession = Depends(get_db)):
    account = await get_account_or_404(session, account_id)

    funded = await session.scalar(
        select(func.sum(FundingModel.amount)).where(
            FundingModel.account_id == account_id
        )
    )
    pending = await session.scalar(
        select(func.sum(AuthorizationModel.authorized_amount)).where(
            AuthorizationModel.account_id == account_id,
            AuthorizationModel.status == AuthorizationStatus.PENDING.value,
        )
    )
    captured = await session.scalar(
        select(func.sum(AuthorizationModel.captured_amount)).where(
            AuthorizationModel.account_id == account_id,
            AuthorizationModel.status == AuthorizationStatus.CAPTURED.value,
        )
    )
    refunded = await session.scalar(
        select(func.sum(RefundModel.amount)).where(RefundModel.account_id == account_id)
    )

    funded = funded or Decimal("0")
    pending = pending or Decimal("0")
    captured = captured or Decimal("0")
    refunded = refunded or Decimal("0")

    available = funded - pending - captured + refunded

    return BalanceResponse(
        account_id=account.id,
        currency=account.currency,
        available=money(available),
        pending=money(pending),
    )


@router.get("/{account_id}/transactions", response_model=TransactionsResponse)
async def get_transactions(account_id: str, session: AsyncSession = Depends(get_db)):
    await get_account_or_404(session, account_id)

    result = await session.scalars(
        select(AuthorizationModel)
        .where(AuthorizationModel.account_id == account_id)
        .order_by(AuthorizationModel.created_at, AuthorizationModel.id)
    )
    authorizations = result.all()

    refund_rows = await session.execute(
        select(RefundModel.authorization_id, func.sum(RefundModel.amount))
        .where(RefundModel.account_id == account_id)
        .group_by(RefundModel.authorization_id)
    )
    refunded_by_authorization = dict(refund_rows.all())

    items = []
    for authorization in authorizations:
        items.append(
            TransactionItem(
                authorization_id=authorization.id,
                merchant=authorization.merchant,
                currency=authorization.currency,
                status=authorization.status,
                authorized_amount=money(authorization.authorized_amount),
                captured_amount=money(authorization.captured_amount),
                refunded_amount=money(refunded_by_authorization.get(authorization.id)),
                created_at=authorization.created_at,
            )
        )

    return TransactionsResponse(items=items)
