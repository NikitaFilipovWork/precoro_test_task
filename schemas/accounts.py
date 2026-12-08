from datetime import datetime

from pydantic import BaseModel

from database.models import AuthorizationStatus


class BalanceResponse(BaseModel):
    account_id: str
    currency: str
    available: str
    pending: str


class TransactionItem(BaseModel):
    authorization_id: str
    merchant: str | None
    currency: str
    status: AuthorizationStatus
    authorized_amount: str
    captured_amount: str
    refunded_amount: str
    created_at: datetime | None


class TransactionsResponse(BaseModel):
    items: list[TransactionItem]
