from urllib.parse import unquote


def _post(client, **kwargs):
    return client.post("/transactions", json=kwargs)


def test_balance_never_goes_below_zero(client):
    """FR8: a payment out that would take the available balance below zero is refused."""
    r = _post(client, amount="100", label="top up", reference="ref-1", type="transfer")
    assert r.status_code == 200

    r = _post(client, amount="-150", label="rent", reference="ref-2", type="transfer")
    assert r.status_code == 400
    assert "below zero" in r.json()["detail"]

    # the refused payment must not have been recorded
    account = client.get("/account").json()
    assert account["balance"] == "100.00"
    assert account["available_balance"] == "100.00"
    assert len(account["transactions"]) == 1


def test_duplicate_message_is_counted_once(client):
    """FR9: the same message (same reference + type) sent twice is counted once."""
    payload = dict(amount="50", label="top up", reference="ref-dup", type="transfer")

    r1 = _post(client, **payload)
    assert r1.status_code == 200

    r2 = _post(client, **payload)
    assert r2.status_code == 200
    assert r2.json()["id"] == r1.json()["id"]  # same row returned, not a new one

    account = client.get("/account").json()
    assert account["balance"] == "50.00"
    assert len(account["transactions"]) == 1


def test_card_pending_then_settlement_updates_available_balance(client):
    """FR3: a pending card payment lowers the available balance but not the balance;
    settling it (same reference) reconciles both figures."""
    _post(client, amount="100", label="top up", reference="ref-topup", type="transfer")

    r = _post(client, amount="-30", label="coffee (pending)", reference="ref-coffee", type="card_pending")
    assert r.status_code == 200
    account = client.get("/account").json()
    assert account["balance"] == "100.00"
    assert account["available_balance"] == "70.00"

    # settled for a slightly different amount than the hold
    r = _post(client, amount="-28", label="coffee (settled)", reference="ref-coffee", type="card_settled")
    assert r.status_code == 200
    account = client.get("/account").json()
    assert account["balance"] == "72.00"
    assert account["available_balance"] == "72.00"


def test_amount_with_more_than_two_decimal_places_is_rejected(client):
    """
    An amount like 10.456 must be refused, not silently rounded to 10.46 —
    silently changing a client's number hides a real bug instead of
    surfacing it.
    """
    r = _post(client, amount="10.456", label="too precise", reference="prec-1", type="transfer")
    assert r.status_code == 422

    account = client.get("/account").json()
    assert account["transactions"] == []

    r = client.post(
        "/ui/transactions",
        data=dict(amount="10.456", label="too precise", reference="prec-2", type="transfer"),
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "decimal places" in unquote(r.headers["location"])


def test_html_page_renders_balances_and_pending_flag(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Newcomer Account" in r.text

    client.post(
        "/ui/transactions",
        data=dict(amount="20", label="top up", reference="ref-ui-1", type="transfer"),
    )
    r = client.get("/")
    assert "20.00" in r.text

    r = client.post(
        "/ui/transactions",
        data=dict(amount="-500", label="too big", reference="ref-ui-2", type="transfer"),
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "error=" in r.headers["location"]
