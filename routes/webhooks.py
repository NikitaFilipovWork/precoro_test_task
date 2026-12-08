import hashlib
import hmac
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import (
    AccountModel,
    AuthorizationModel,
    AuthorizationStatus,
    FundingModel,
    RefundModel,
    WebhookEventModel,
)
from database.session import get_db
from schemas.webhooks import (
    AccountFundedData,
    AuthorizationCreatedData,
    AuthorizationData,
    RefundCreatedData,
    WebhookEvent,
)

SECRET = os.getenv("PAYFLOW_WEBHOOK_SECRET", "whsec_test_123")

router = APIRouter()


@router.post("/webhooks")
async def receive_webhook(
        request: Request,
        session: AsyncSession = Depends(get_db)
):
    raw_body = await request.body()
    expected = hmac.new(SECRET.encode(), raw_body, hashlib.sha256).hexdigest()
    received = request.headers.get("X-PayFlow-Signature", "")

    if not hmac.compare_digest(expected, received):
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        event = WebhookEvent.model_validate_json(raw_body)
    except ValidationError:
        raise HTTPException(status_code=400, detail="Invalid event")

    account_id = str(event.data.get("account_id", ""))
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:account_id))"),
        {"account_id": account_id},
    )

    if await session.get(WebhookEventModel, event.id):
        return {"status": "duplicate"}

    session.add(
        WebhookEventModel(
            id=event.id,
            type=event.type,
            created_at=event.created_at,
            payload=event.data,
        )
    )

    try:
        if event.type == "account.funded":
            await handle_account_funded(session, event)
        elif event.type == "authorization.created":
            await handle_authorization_created(session, event)
        elif event.type == "authorization.captured":
            await handle_authorization_captured(session, event)
        elif event.type == "authorization.reversed":
            await handle_authorization_reversed(session, event)
        elif event.type == "refund.created":
            await handle_refund_created(session, event)
    except ValidationError:
        raise HTTPException(status_code=400, detail="Invalid event data")

    await session.commit()
    return {"status": "ok"}


async def get_or_create_authorization(
    session: AsyncSession, data: AuthorizationData
) -> AuthorizationModel:
    authorization = await session.get(AuthorizationModel, data.authorization_id)
    if authorization is None:
        authorization = AuthorizationModel(
            id=data.authorization_id,
            account_id=data.account_id,
            currency=data.currency,
            status=AuthorizationStatus.PENDING.value,
        )
        session.add(authorization)
    return authorization


async def handle_account_funded(session: AsyncSession, event: WebhookEvent):
    data = AccountFundedData(**event.data)

    account = await session.get(AccountModel, data.account_id)
    if account is None:
        account = AccountModel(
            id=data.account_id,
            currency=data.currency,
            created_at=event.created_at,
        )
        session.add(account)
    elif account.currency != data.currency:
        return

    session.add(
        FundingModel(
            event_id=event.id,
            account_id=data.account_id,
            amount=data.amount,
            currency=data.currency,
            created_at=event.created_at,
        )
    )


async def handle_authorization_created(session: AsyncSession, event: WebhookEvent):
    data = AuthorizationCreatedData(**event.data)
    authorization = await get_or_create_authorization(session, data)
    authorization.merchant = data.merchant
    authorization.authorized_amount = data.amount
    authorization.created_at = event.created_at


async def handle_authorization_captured(session: AsyncSession, event: WebhookEvent):
    data = AuthorizationData(**event.data)
    authorization = await get_or_create_authorization(session, data)
    authorization.status = AuthorizationStatus.CAPTURED.value
    authorization.captured_amount = data.amount


async def handle_authorization_reversed(session: AsyncSession, event: WebhookEvent):
    data = AuthorizationData(**event.data)
    authorization = await get_or_create_authorization(session, data)
    authorization.reversed_amount = data.amount
    if authorization.status != AuthorizationStatus.CAPTURED.value:
        authorization.status = AuthorizationStatus.REVERSED.value


async def handle_refund_created(session: AsyncSession, event: WebhookEvent):
    data = RefundCreatedData(**event.data)
    if await session.get(RefundModel, data.refund_id):
        return
    session.add(
        RefundModel(
            id=data.refund_id,
            authorization_id=data.authorization_id,
            account_id=data.account_id,
            amount=data.amount,
            currency=data.currency,
            created_at=event.created_at,
        )
    )
