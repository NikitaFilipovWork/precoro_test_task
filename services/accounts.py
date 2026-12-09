from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import AccountModel


def money(value: Decimal | None) -> str:
    if value is None:
        value = Decimal("0")
    return f"{value:.2f}"


async def get_account_or_404(session: AsyncSession, account_id: str) -> AccountModel:
    account = await session.get(AccountModel, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return account
