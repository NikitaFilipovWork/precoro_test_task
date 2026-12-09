import hashlib
import hmac
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import WebhookEventModel
from database.session import get_db
from schemas.webhooks import WebhookEvent

from services.webhooks import handle_account_funded, handle_authorization_created, handle_authorization_captured, \
    handle_authorization_reversed, handle_refund_created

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
