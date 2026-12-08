from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class WebhookEvent(BaseModel):
    id: str
    type: str
    created_at: datetime
    data: dict


class AccountFundedData(BaseModel):
    account_id: str
    amount: Decimal
    currency: str


class AuthorizationData(BaseModel):
    account_id: str
    authorization_id: str
    amount: Decimal
    currency: str


class AuthorizationCreatedData(AuthorizationData):
    merchant: str


class RefundCreatedData(AuthorizationData):
    refund_id: str
