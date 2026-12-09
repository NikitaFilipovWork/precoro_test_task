from sqlalchemy.ext.asyncio import AsyncSession

from schemas.webhooks import (
    AccountFundedData,
    AuthorizationCreatedData,
    AuthorizationData,
    RefundCreatedData,
    WebhookEvent,
)

from database.models import (
    AccountModel,
    AuthorizationModel,
    AuthorizationStatus,
    FundingModel,
    RefundModel,
)


async def get_or_create_authorization(
    session: AsyncSession,
    data: AuthorizationData,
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
