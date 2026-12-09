import hashlib
import hmac
import json

SECRET = "whsec_test_123"

HAPPY_PATH = [
    {
        "id": "evt_0001",
        "type": "account.funded",
        "created_at": "2026-10-19T10:00:00Z",
        "data": {"account_id": "acc_1", "amount": "1000.00", "currency": "USD"},
    },
    {
        "id": "evt_0002",
        "type": "authorization.created",
        "created_at": "2026-10-19T10:01:00Z",
        "data": {"account_id": "acc_1", "authorization_id": "auth_100", "amount": "125.50", "currency": "USD", "merchant": "AWS"},
    },
    {
        "id": "evt_0003",
        "type": "authorization.created",
        "created_at": "2026-10-19T10:02:00Z",
        "data": {"account_id": "acc_1", "authorization_id": "auth_101", "amount": "40.00", "currency": "USD", "merchant": "Uber"},
    },
    {
        "id": "evt_0004",
        "type": "authorization.captured",
        "created_at": "2026-10-19T10:05:00Z",
        "data": {"account_id": "acc_1", "authorization_id": "auth_100", "amount": "125.50", "currency": "USD"},
    },
    {
        "id": "evt_0005",
        "type": "authorization.created",
        "created_at": "2026-10-19T10:10:00Z",
        "data": {"account_id": "acc_1", "authorization_id": "auth_102", "amount": "300.00", "currency": "USD", "merchant": "Hilton"},
    },
    {
        "id": "evt_0006",
        "type": "authorization.reversed",
        "created_at": "2026-10-19T10:12:00Z",
        "data": {"account_id": "acc_1", "authorization_id": "auth_101", "amount": "40.00", "currency": "USD"},
    },
    {
        "id": "evt_0007",
        "type": "authorization.captured",
        "created_at": "2026-10-19T11:00:00Z",
        "data": {"account_id": "acc_1", "authorization_id": "auth_102", "amount": "300.00", "currency": "USD"},
    },
    {
        "id": "evt_0008",
        "type": "refund.created",
        "created_at": "2026-10-19T12:00:00Z",
        "data": {"account_id": "acc_1", "refund_id": "re_500", "authorization_id": "auth_100", "amount": "25.50", "currency": "USD"},
    },
    {
        "id": "evt_0009",
        "type": "authorization.created",
        "created_at": "2026-10-19T12:30:00Z",
        "data": {"account_id": "acc_1", "authorization_id": "auth_103", "amount": "15.00", "currency": "USD", "merchant": "Slack"},
    },
]


async def send_event(client, event, secret=SECRET):
    body = json.dumps(event).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return await client.post(
        "/webhooks",
        content=body,
        headers={"Content-Type": "application/json", "X-PayFlow-Signature": signature},
    )


async def get_balance(client):
    response = await client.get("/accounts/acc_1/balance")
    assert response.status_code == 200
    return response.json()


async def test_invalid_signature_returns_401(client):
    response = await send_event(client, HAPPY_PATH[0], secret="wrong_secret")

    assert response.status_code == 401


async def test_happy_path(client):
    for event in HAPPY_PATH:
        response = await send_event(client, event)
        assert response.status_code == 200

    assert await get_balance(client) == {
        "account_id": "acc_1",
        "currency": "USD",
        "available": "585.00",
        "pending": "15.00",
    }

    response = await client.get("/accounts/acc_1/transactions")
    items = {item["authorization_id"]: item for item in response.json()["items"]}

    assert items["auth_100"]["status"] == "captured"
    assert items["auth_100"]["captured_amount"] == "125.50"
    assert items["auth_100"]["refunded_amount"] == "25.50"
    assert items["auth_101"]["status"] == "reversed"
    assert items["auth_102"]["status"] == "captured"
    assert items["auth_103"]["status"] == "pending"
    assert items["auth_103"]["authorized_amount"] == "15.00"


async def test_duplicate_event_is_counted_once(client):
    for event in HAPPY_PATH:
        await send_event(client, event)

    response = await send_event(client, HAPPY_PATH[0])

    assert response.status_code == 200
    assert response.json() == {"status": "duplicate"}
    assert (await get_balance(client))["available"] == "585.00"


async def test_events_in_reverse_order(client):
    for event in reversed(HAPPY_PATH):
        response = await send_event(client, event)
        assert response.status_code == 200

    balance = await get_balance(client)
    assert balance["available"] == "585.00"
    assert balance["pending"] == "15.00"


async def test_unknown_event_type_returns_200(client):
    event = {
        "id": "evt_9999",
        "type": "card.frozen",
        "created_at": "2026-10-19T13:00:00Z",
        "data": {"account_id": "acc_1", "card_id": "card_1"},
    }

    response = await send_event(client, event)

    assert response.status_code == 200


async def test_unknown_account_returns_404(client):
    balance = await client.get("/accounts/unknown/balance")
    transactions = await client.get("/accounts/unknown/transactions")

    assert balance.status_code == 404
    assert transactions.status_code == 404
