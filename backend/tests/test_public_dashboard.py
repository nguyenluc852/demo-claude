"""The visitor-facing surface, the tenant portal, and the dashboard aggregates."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.common.periods import current_period
from app.core.constants import (
    AuthScheme,
    Business,
    Collection,
    Field,
    Header,
    InvoiceStatus,
    LeadStatus,
    Limits,
    QueryParam,
    Route,
    ServiceCategory,
    ServiceCode,
    ServiceUnit,
    UserRole,
)
from app.core.messages import ErrorCode, ErrorMessage
from tests.conftest import API
from tests.factories import (
    building_services,
    create_building,
    create_contract,
    create_room,
    default_building_id,
    save_reading,
)

PERIOD = "2026-08"
EARLIER_PERIOD = "2026-07"
EXPECTED_TOTAL = 4_005_000
PART_PAYMENT = 1_000_000
# Deliberately the older period's, so a balance that reports the newest invoice's
# due date instead of the earliest one fails.
EARLIEST_DUE = datetime(2026, 8, 5, tzinfo=UTC)
LATEST_DUE = datetime(2026, 9, 5, tzinfo=UTC)


def test_homepage_lists_rooms_without_a_token(
    client: TestClient, auth: dict[str, str]
) -> None:
    create_room(client, auth)
    response = client.get(f"{API}{Route.PUBLIC_ROOMS}")
    assert response.status_code == 200
    room = response.json()["data"][0]
    assert room["room_number"] == "101"
    # Operational fields must not leak to visitors.
    assert "created_at" not in room


def test_contact_form_records_a_lead(client: TestClient, auth: dict[str, str]) -> None:
    submitted = client.post(
        f"{API}{Route.PUBLIC_LEADS}",
        json={"name": "Khach", "phone": "0900000000", "email": "khach@example.com"},
    )
    assert submitted.status_code == 201

    listed = client.get(f"{API}{Route.LEADS}", headers=auth)
    assert listed.json()["meta"]["total"] == 1
    assert listed.json()["data"][0]["name"] == "Khach"


def test_lead_listing_needs_a_token(client: TestClient) -> None:
    assert client.get(f"{API}{Route.LEADS}").status_code == 401


def test_summary_counts_rooms_and_money(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    create_room(client, auth, room_number="102")
    save_reading(client, auth, room["id"], PERIOD, 150, 12)

    data = client.get(f"{API}{Route.DASHBOARD_SUMMARY}", headers=auth).json()["data"]
    assert data["total_rooms"] == 2
    assert data["occupied_rooms"] == 1
    assert data["available_rooms"] == 1
    assert data["active_contracts"] == 1
    assert data["unpaid_invoices"] == 1
    assert data["outstanding_amount"] == EXPECTED_TOTAL


def test_revenue_splits_rent_from_services(client: TestClient, auth: dict[str, str]) -> None:
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    save_reading(client, auth, room["id"], PERIOD, 150, 12)

    data = client.get(
        f"{API}{Route.DASHBOARD_REVENUE}?{QueryParam.MONTHS}=12", headers=auth
    ).json()["data"]
    assert len(data["points"]) == 12
    billed = next(point for point in data["points"] if point["period"] == PERIOD)
    assert billed["room_revenue"] == 3_000_000
    assert billed["service_revenue"] == EXPECTED_TOTAL - 3_000_000
    assert billed["total_revenue"] == EXPECTED_TOTAL


def _verified_tenant_token(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> str:
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    save_reading(client, auth, room["id"], PERIOD, 150, 12)

    account = mongo_database[Collection.USERS].find_one({Field.EMAIL: "tenant@example.com"})
    client.post(
        f"{API}{Route.AUTH_VERIFY}?{QueryParam.TOKEN}={account[Field.VERIFICATION_TOKEN]}"
    )
    login = client.post(
        f"{API}{Route.AUTH_LOGIN}",
        json={"email": "tenant@example.com", "password": "0912345678"},
    )
    assert login.status_code == 200
    token: str = login.json()["data"]["access_token"]
    return token


def test_tenant_cannot_log_in_before_verifying(
    client: TestClient, auth: dict[str, str]
) -> None:
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    response = client.post(
        f"{API}{Route.AUTH_LOGIN}",
        json={"email": "tenant@example.com", "password": "0912345678"},
    )
    assert response.status_code == 401


def test_verified_tenant_sees_only_their_own_data(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    token = _verified_tenant_token(client, auth, mongo_database)
    headers = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}

    overview = client.get(f"{API}{Route.TENANT_ME}", headers=headers)
    assert overview.status_code == 200
    assert overview.json()["data"]["contract"]["tenant_name"] == "Nguyen Van A"
    assert overview.json()["data"]["room"]["room_number"] == "101"

    # The reading above billed a draft invoice for this very contract, yet the
    # portal reports nothing: only InvoiceStatus.TENANT_VISIBLE reaches a tenant.
    # Drop that filter and this count goes back to 1 instead of failing quietly.
    invoices = client.get(f"{API}{Route.TENANT_INVOICES}", headers=headers)
    assert invoices.json()["meta"]["total"] == 0
    assert invoices.json()["data"] == []


def test_tenant_never_sees_a_draft_invoice(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    """A draft is not issued yet, so the portal must hide it — count included.

    The count is the easy half to get wrong: a filtered page with an unfiltered
    count_documents would still tell the tenant an invoice exists.
    """
    token = _verified_tenant_token(client, auth, mongo_database)
    headers = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}

    staff_view = client.get(f"{API}{Route.INVOICES}", headers=auth).json()
    assert staff_view["data"][0][Field.STATUS] == InvoiceStatus.DRAFT

    tenant_view = client.get(f"{API}{Route.TENANT_INVOICES}", headers=headers).json()
    assert tenant_view["data"] == []
    assert tenant_view["meta"]["total"] == 0


def test_tenant_sees_an_invoice_once_it_has_been_sent(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    token = _verified_tenant_token(client, auth, mongo_database)
    headers = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}

    draft = client.get(f"{API}{Route.INVOICES}", headers=auth).json()["data"][0]
    sent = client.post(
        f"{API}{Route.INVOICE_SEND.format(invoice_id=draft['id'])}", headers=auth
    )
    assert sent.status_code == 200
    assert sent.json()["data"][Field.STATUS] == InvoiceStatus.UNPAID

    listed = client.get(f"{API}{Route.TENANT_INVOICES}", headers=headers).json()
    assert listed["meta"]["total"] == 1
    assert listed["data"][0][Field.STATUS] == InvoiceStatus.UNPAID


def test_tenant_keeps_seeing_partially_paid_and_paid_invoices(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    token = _verified_tenant_token(client, auth, mongo_database)
    headers = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}

    invoice = client.get(f"{API}{Route.INVOICES}", headers=auth).json()["data"][0]
    client.post(f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice['id'])}", headers=auth)
    payment_url = f"{API}{Route.INVOICE_PAYMENT.format(invoice_id=invoice['id'])}"

    for amount, expected in (
        (EXPECTED_TOTAL / 2, InvoiceStatus.PARTIALLY_PAID),
        (EXPECTED_TOTAL, InvoiceStatus.PAID),
    ):
        paid = client.patch(payment_url, json={"paid_amount": amount}, headers=auth)
        assert paid.json()["data"][Field.STATUS] == expected

        listed = client.get(f"{API}{Route.TENANT_INVOICES}", headers=headers).json()
        assert listed["meta"]["total"] == 1
        assert listed["data"][0][Field.STATUS] == expected


def _tenant_headers(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> dict[str, str]:
    token = _verified_tenant_token(client, auth, mongo_database)
    return {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}


def _invoice_for(
    client: TestClient, auth: dict[str, str], period: str, room_number: str = "101"
) -> dict[str, Any]:
    listed = client.get(f"{API}{Route.INVOICES}", headers=auth).json()["data"]
    return next(
        row
        for row in listed
        if row[Field.PERIOD] == period and row[Field.ROOM_NUMBER] == room_number
    )


def _send(client: TestClient, auth: dict[str, str], invoice: dict[str, Any]) -> None:
    response = client.post(
        f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice['id'])}", headers=auth
    )
    assert response.status_code == 200, response.text


def _pay(
    client: TestClient, auth: dict[str, str], invoice: dict[str, Any], amount: float
) -> dict[str, Any]:
    response = client.patch(
        f"{API}{Route.INVOICE_PAYMENT.format(invoice_id=invoice['id'])}",
        json={"paid_amount": amount},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    paid: dict[str, Any] = response.json()["data"]
    return paid


def _two_period_tenant(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> tuple[dict[str, str], dict[str, Any], dict[str, Any]]:
    """A verified tenant billed for two periods, oldest returned first.

    The earlier period is added after the later one on purpose: the balance must
    order by period, not by the order the invoices happened to be written in.
    """
    headers = _tenant_headers(client, auth, mongo_database)
    newest = _invoice_for(client, auth, PERIOD)
    save_reading(client, auth, newest[Field.ROOM_ID], EARLIER_PERIOD, 100, 8)
    oldest = _invoice_for(client, auth, EARLIER_PERIOD)
    return headers, oldest, newest


def _set_due_dates(mongo_database: Any, room_id: str) -> None:
    invoices = mongo_database[Collection.INVOICES]
    for period, due in ((EARLIER_PERIOD, EARLIEST_DUE), (PERIOD, LATEST_DUE)):
        invoices.update_one(
            {Field.ROOM_ID: room_id, Field.PERIOD: period},
            {"$set": {Field.DUE_DATE: due}},
        )


def _balance(client: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    response = client.get(f"{API}{Route.TENANT_ME}", headers=headers)
    assert response.status_code == 200, response.text
    balance: dict[str, Any] = response.json()["data"]["balance"]
    return balance


def test_balance_splits_a_part_paid_older_invoice_from_the_current_one(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    """The case the split exists for: previous_due is the remainder, not the total.

    An older invoice that was half settled still owes the difference; summing its
    full amount would over-report, and dropping it would under-report.
    """
    headers, oldest, newest = _two_period_tenant(client, auth, mongo_database)
    _send(client, auth, oldest)
    _send(client, auth, newest)

    paid = _pay(client, auth, oldest, PART_PAYMENT)
    assert paid[Field.STATUS] == InvoiceStatus.PARTIALLY_PAID

    remaining = oldest[Field.TOTAL] - PART_PAYMENT
    balance = _balance(client, headers)
    assert balance["current_due"] == newest[Field.TOTAL]
    assert balance["previous_due"] == remaining
    assert balance["outstanding"] == newest[Field.TOTAL] + remaining
    assert balance["current_period"] == PERIOD
    assert balance["unpaid_count"] == 2


def test_balance_leaves_out_a_fully_paid_invoice(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    headers, oldest, newest = _two_period_tenant(client, auth, mongo_database)
    _send(client, auth, oldest)
    _send(client, auth, newest)

    paid = _pay(client, auth, oldest, oldest[Field.TOTAL])
    assert paid[Field.STATUS] == InvoiceStatus.PAID

    balance = _balance(client, headers)
    assert balance["outstanding"] == newest[Field.TOTAL]
    assert balance["current_due"] == newest[Field.TOTAL]
    assert balance["previous_due"] == 0
    assert balance["unpaid_count"] == 1


def test_balance_leaves_out_a_draft_invoice(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    """A draft is not issued, so it is not owed — same rule as the invoice list."""
    headers, oldest, newest = _two_period_tenant(client, auth, mongo_database)
    _send(client, auth, newest)
    assert _invoice_for(client, auth, EARLIER_PERIOD)[Field.STATUS] == InvoiceStatus.DRAFT

    balance = _balance(client, headers)
    assert balance["outstanding"] == newest[Field.TOTAL]
    assert balance["previous_due"] == 0
    assert balance["unpaid_count"] == 1
    assert oldest[Field.TOTAL] > 0  # the draft had a real amount and was still skipped


def test_balance_is_empty_when_nothing_is_owed(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    headers, oldest, newest = _two_period_tenant(client, auth, mongo_database)
    for invoice in (oldest, newest):
        _send(client, auth, invoice)
        _pay(client, auth, invoice, invoice[Field.TOTAL])

    balance = _balance(client, headers)
    assert balance["outstanding"] == 0
    assert balance["current_due"] == 0
    assert balance["previous_due"] == 0
    assert balance["unpaid_count"] == 0
    assert balance[Field.DUE_DATE] is None
    assert balance["current_period"] is None


def test_balance_reports_the_earliest_due_date_not_the_newest_periods(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    headers, oldest, newest = _two_period_tenant(client, auth, mongo_database)
    _send(client, auth, oldest)
    _send(client, auth, newest)
    _set_due_dates(mongo_database, newest[Field.ROOM_ID])

    due = datetime.fromisoformat(_balance(client, headers)[Field.DUE_DATE])
    assert due.replace(tzinfo=UTC) == EARLIEST_DUE


def test_balance_counts_only_the_tenants_own_contract(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    headers, oldest, newest = _two_period_tenant(client, auth, mongo_database)

    neighbour = create_room(client, auth, room_number="102")
    create_contract(
        client,
        auth,
        neighbour["id"],
        tenant_email="other@example.com",
        tenant_phone="0987654321",
    )
    save_reading(client, auth, neighbour["id"], PERIOD, 200, 20)

    for invoice in client.get(f"{API}{Route.INVOICES}", headers=auth).json()["data"]:
        _send(client, auth, invoice)

    balance = _balance(client, headers)
    assert balance["unpaid_count"] == 2
    assert balance["outstanding"] == oldest[Field.TOTAL] + newest[Field.TOTAL]


def test_staff_invoice_list_still_shows_drafts(
    client: TestClient, auth: dict[str, str]
) -> None:
    """Hiding drafts from the tenant must not thin out the CMS screen."""
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    save_reading(client, auth, room["id"], PERIOD, 150, 12)

    listed = client.get(f"{API}{Route.INVOICES}", headers=auth).json()
    assert listed["meta"]["total"] == 1
    assert listed["data"][0][Field.STATUS] == InvoiceStatus.DRAFT

    filtered = client.get(
        f"{API}{Route.INVOICES}?{QueryParam.STATUS}={InvoiceStatus.DRAFT}", headers=auth
    ).json()
    assert filtered["meta"]["total"] == 1


def test_tenant_does_not_see_another_contracts_sent_invoice(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    token = _verified_tenant_token(client, auth, mongo_database)
    headers = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}

    neighbour = create_room(client, auth, room_number="102")
    create_contract(
        client, auth, neighbour["id"], tenant_email="other@example.com", tenant_phone="0987654321"
    )
    save_reading(client, auth, neighbour["id"], PERIOD, 200, 20)

    for invoice in client.get(f"{API}{Route.INVOICES}", headers=auth).json()["data"]:
        client.post(
            f"{API}{Route.INVOICE_SEND.format(invoice_id=invoice['id'])}", headers=auth
        )

    listed = client.get(f"{API}{Route.TENANT_INVOICES}", headers=headers).json()
    assert listed["meta"]["total"] == 1
    assert {row["room_number"] for row in listed["data"]} == {"101"}


def test_tenant_account_without_a_contract_gets_the_shared_message(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    token = _verified_tenant_token(client, auth, mongo_database)
    headers = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}
    mongo_database[Collection.USERS].update_one(
        {Field.EMAIL: "tenant@example.com"}, {"$set": {Field.CONTRACT_ID: None}}
    )

    response = client.get(f"{API}{Route.TENANT_INVOICES}", headers=headers)
    assert response.status_code == 404
    assert response.json()["error"]["message"] == ErrorMessage.TENANT_NO_CONTRACT


def test_tenant_is_locked_out_of_the_cms(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    token = _verified_tenant_token(client, auth, mongo_database)
    headers = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}
    assert client.get(f"{API}{Route.ROOMS}", headers=headers).status_code == 403
    assert client.get(f"{API}{Route.USERS}", headers=headers).status_code == 403


def test_admin_lists_and_deletes_accounts(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    _verified_tenant_token(client, auth, mongo_database)
    listed = client.get(f"{API}{Route.USERS}", headers=auth).json()
    assert listed["meta"]["total"] == 2

    tenant = next(u for u in listed["data"] if u["role"] == UserRole.TENANT)
    assert client.delete(
        f"{API}{Route.USER_DETAIL.format(user_id=tenant['id'])}", headers=auth
    ).status_code == 204


def test_admin_cannot_delete_their_own_account(
    client: TestClient, auth: dict[str, str]
) -> None:
    me = client.get(f"{API}{Route.AUTH_ME}", headers=auth).json()["data"]
    response = client.delete(
        f"{API}{Route.USER_DETAIL.format(user_id=me['id'])}", headers=auth
    )
    assert response.status_code == 400


def test_price_changes_do_not_rewrite_issued_invoices(
    client: TestClient, auth: dict[str, str]
) -> None:
    room = create_room(client, auth)
    create_contract(client, auth, room["id"])
    save_reading(client, auth, room["id"], PERIOD, 150, 12)

    services = client.get(f"{API}{Route.SERVICES}", headers=auth).json()["data"]
    electricity = next(s for s in services if s["code"] == "electricity")
    client.patch(
        f"{API}{Route.SERVICE_DETAIL.format(service_id=electricity['id'])}",
        json={"unit_price": 9_999},
        headers=auth,
    )

    invoice = client.get(f"{API}{Route.INVOICES}", headers=auth).json()["data"][0]
    billed = next(line for line in invoice["lines"] if line["code"] == "electricity")
    assert billed["unit_price"] == 3_500
    assert invoice["total"] == EXPECTED_TOTAL



VISIT_DATE = "2026-12-20"
VISIT_TIME = "09:30"
VISITOR = {"name": "Khach", "phone": "0900000000"}


def _submit_lead(client: TestClient, **extra: str) -> Any:
    return client.post(f"{API}{Route.PUBLIC_LEADS}", json={**VISITOR, **extra})


def test_lead_keeps_the_requested_visit_slot(client: TestClient, auth: dict[str, str]) -> None:
    submitted = _submit_lead(client, visit_date=VISIT_DATE, visit_time=VISIT_TIME)
    assert submitted.status_code == 201

    lead = client.get(f"{API}{Route.LEADS}", headers=auth).json()["data"][0]
    assert lead["visit_date"] == VISIT_DATE
    assert lead["visit_time"] == VISIT_TIME


def test_lead_visit_time_needs_a_date(client: TestClient) -> None:
    response = _submit_lead(client, visit_time=VISIT_TIME)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == ErrorCode.VALIDATION_ERROR


def test_lead_accepts_a_date_without_a_time(client: TestClient, auth: dict[str, str]) -> None:
    assert _submit_lead(client, visit_date=VISIT_DATE).status_code == 201
    lead = client.get(f"{API}{Route.LEADS}", headers=auth).json()["data"][0]
    assert lead["visit_date"] == VISIT_DATE
    assert lead["visit_time"] is None


@pytest.mark.parametrize(
    "visit_time",
    # Both ends of the opening hours are inclusive, so the first rejected minutes
    # sit just outside them. "8:30" is what a bare strptime would let through.
    ["07:59", "20:01", "25:99", "8h", "8:30"],
)
def test_lead_visit_time_outside_opening_hours_is_rejected(
    client: TestClient, visit_time: str
) -> None:
    response = _submit_lead(client, visit_date=VISIT_DATE, visit_time=visit_time)
    assert response.status_code == 422


@pytest.mark.parametrize("visit_time", [Limits.VISIT_TIME_MIN, Limits.VISIT_TIME_MAX])
def test_lead_visit_time_at_the_opening_hour_edges_is_accepted(
    client: TestClient, visit_time: str
) -> None:
    response = _submit_lead(client, visit_date=VISIT_DATE, visit_time=visit_time)
    assert response.status_code == 201


@pytest.mark.parametrize("visit_date", ["2026-13-40", "20/12/2026", "2026-1-5"])
def test_lead_visit_date_must_be_a_real_date(client: TestClient, visit_date: str) -> None:
    assert _submit_lead(client, visit_date=visit_date).status_code == 422


def test_old_lead_without_visit_fields_still_lists(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    # A lead written before the visit slot existed: the keys are absent, not null.
    mongo_database[Collection.LEADS].insert_one(
        {
            "name": "Khach cu",
            "phone": "0900000001",
            "email": None,
            "message": None,
            Field.ROOM_ID: None,
            Field.STATUS: LeadStatus.NEW,
            Field.CREATED_AT: datetime.now(UTC),
        }
    )

    response = client.get(f"{API}{Route.LEADS}", headers=auth)
    assert response.status_code == 200
    lead = response.json()["data"][0]
    assert lead["visit_date"] is None
    assert lead["visit_time"] is None


PUBLIC_SERVICE_KEYS = {"building_name", "name", "unit_price", "unit", "category"}


@pytest.fixture
def toggled_services(client: TestClient, auth: dict[str, str]) -> Iterator[tuple[str, str]]:
    """One switched-on and one switched-off service in the default building."""
    suffix = uuid4().hex[:8]
    building_id = default_building_id(client, auth)
    created: list[dict[str, Any]] = []
    for active in (True, False):
        response = client.post(
            f"{API}{Route.SERVICES}",
            json={
                "building_id": building_id,
                "code": f"test-{active}-{suffix}",
                "name": f"Dich vu {active} {suffix}",
                "unit_price": 20_000,
                "unit": ServiceUnit.PER_MONTH,
                "category": ServiceCategory.FIXED,
                "active": active,
            },
            headers=auth,
        )
        assert response.status_code == 201, response.text
        created.append(response.json()["data"])
    yield created[0]["name"], created[1]["name"]


def test_public_services_list_only_active_prices(
    client: TestClient, toggled_services: tuple[str, str]
) -> None:
    active_name, inactive_name = toggled_services
    response = client.get(f"{API}{Route.PUBLIC_SERVICES}")
    assert response.status_code == 200
    names = [service["name"] for service in response.json()["data"]]
    assert active_name in names
    assert inactive_name not in names


def test_public_services_hide_internal_fields(
    client: TestClient, toggled_services: tuple[str, str]
) -> None:
    services = client.get(f"{API}{Route.PUBLIC_SERVICES}").json()["data"]
    assert services
    for service in services:
        assert set(service) == PUBLIC_SERVICE_KEYS


def test_public_services_put_metered_prices_first(client: TestClient) -> None:
    body = client.get(f"{API}{Route.PUBLIC_SERVICES}").json()
    categories = [service["category"] for service in body["data"]]
    assert categories == sorted(categories, key=lambda c: c != ServiceCategory.METERED)
    assert body["meta"]["total"] == len(body["data"])


def test_public_services_needs_no_token_but_admin_list_does(client: TestClient) -> None:
    assert client.get(f"{API}{Route.PUBLIC_SERVICES}").status_code == 200
    assert client.get(f"{API}{Route.SERVICES}").status_code == 401


def _new_service(building_id: str, code: str) -> dict[str, Any]:
    return {
        "building_id": building_id,
        "code": code,
        "name": f"Dich vu {code}",
        "unit_price": 20_000,
        "unit": ServiceUnit.PER_MONTH,
        "category": ServiceCategory.FIXED,
    }


def test_service_code_is_unique_per_building_not_globally(
    client: TestClient, auth: dict[str, str]
) -> None:
    first = create_building(client, auth, name="Toa A")
    second = create_building(client, auth, name="Toa B")

    for building in (first, second):
        created = client.post(
            f"{API}{Route.SERVICES}", json=_new_service(building["id"], "parking"), headers=auth
        )
        assert created.status_code == 201, created.text
        assert created.json()["data"]["building_id"] == building["id"]

    taken = client.post(
        f"{API}{Route.SERVICES}", json=_new_service(first["id"], "parking"), headers=auth
    )
    assert taken.status_code == 409
    assert taken.json()["error"]["message"] == ErrorMessage.SERVICE_CODE_TAKEN


def test_service_creation_needs_an_existing_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    response = client.post(
        f"{API}{Route.SERVICES}", json=_new_service(str(ObjectId()), "parking"), headers=auth
    )
    assert response.status_code == 404
    assert response.json()["error"]["message"] == ErrorMessage.BUILDING_NOT_FOUND


def test_new_building_gets_the_default_price_list(
    client: TestClient, auth: dict[str, str]
) -> None:
    building = create_building(client, auth, name="Toa Moi")

    services = building_services(client, auth, building["id"])

    codes = {service["code"] for service in services}
    assert {
        ServiceCode.ELECTRICITY,
        ServiceCode.WATER,
        "internet",
        "security",
        "sanitation",
        ServiceCode.EV_CHARGING,
    } <= codes
    assert all(service["building_id"] == building["id"] for service in services)


def test_service_list_filters_by_building(client: TestClient, auth: dict[str, str]) -> None:
    default_id = default_building_id(client, auth)
    other = create_building(client, auth, name="Toa B")

    everything = client.get(f"{API}{Route.SERVICES}", headers=auth).json()
    scoped = building_services(client, auth, other["id"])

    assert {service["building_id"] for service in scoped} == {other["id"]}
    assert everything["meta"]["total"] == len(scoped) + len(
        building_services(client, auth, default_id)
    )


def test_public_services_are_labelled_with_their_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    create_building(client, auth, name="Toa B")

    services = client.get(f"{API}{Route.PUBLIC_SERVICES}").json()["data"]

    names = [service["building_name"] for service in services]
    assert set(names) == {"Toa B", Business.DEFAULT_BUILDING_NAME}
    # Grouped by building first, so each building's prices sit together.
    assert names == sorted(names)
    for service in services:
        assert "building_id" not in service


def _two_buildings(client: TestClient, auth: dict[str, str]) -> tuple[str, str]:
    """Building A: two rooms, one let and billed this month. Building B: one room,
    let and billed with a different usage, so every total differs between them."""
    first = default_building_id(client, auth)
    second = create_building(client, auth, name="Toa B")["id"]

    let_a = create_room(client, auth, building_id=first)
    create_room(client, auth, room_number="102", building_id=first)
    create_contract(client, auth, let_a["id"])
    save_reading(client, auth, let_a["id"], current_period(), 150, 12)

    let_b = create_room(client, auth, building_id=second)
    create_contract(
        client, auth, let_b["id"], tenant_email="b@example.com", tenant_phone="0911111111"
    )
    save_reading(client, auth, let_b["id"], current_period(), 50, 4)
    return first, second


def _summary(client: TestClient, auth: dict[str, str], building_id: str | None) -> Any:
    params = {QueryParam.BUILDING_ID: building_id} if building_id else {}
    response = client.get(f"{API}{Route.DASHBOARD_SUMMARY}", params=params, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _revenue(client: TestClient, auth: dict[str, str], building_id: str | None) -> Any:
    params: dict[str, Any] = {QueryParam.MONTHS: 12}
    if building_id:
        params[QueryParam.BUILDING_ID] = building_id
    response = client.get(f"{API}{Route.DASHBOARD_REVENUE}", params=params, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _invoice_total(client: TestClient, auth: dict[str, str], building_id: str) -> float:
    invoices = client.get(
        f"{API}{Route.INVOICES}", params={QueryParam.BUILDING_ID: building_id}, headers=auth
    ).json()["data"]
    return float(sum(invoice["total"] for invoice in invoices))


def test_summary_counts_only_the_chosen_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    first, second = _two_buildings(client, auth)
    first_total = _invoice_total(client, auth, first)

    data = _summary(client, auth, first)

    assert data["total_rooms"] == 2
    assert data["occupied_rooms"] == 1
    assert data["available_rooms"] == 1
    assert data["active_contracts"] == 1
    assert data["unpaid_invoices"] == 1
    assert data["outstanding_amount"] == first_total
    assert data["current_month_revenue"] == first_total
    assert first_total != _invoice_total(client, auth, second)


def test_summary_without_a_building_adds_both(client: TestClient, auth: dict[str, str]) -> None:
    first, second = _two_buildings(client, auth)

    both = _summary(client, auth, None)
    one, other = _summary(client, auth, first), _summary(client, auth, second)

    assert both["total_rooms"] == 3
    for key in both:
        assert both[key] == one[key] + other[key], key


def test_revenue_series_filters_by_building(client: TestClient, auth: dict[str, str]) -> None:
    first, second = _two_buildings(client, auth)

    one, other = _revenue(client, auth, first), _revenue(client, auth, second)
    both = _revenue(client, auth, None)

    assert one["total_revenue"] == _invoice_total(client, auth, first)
    assert other["total_revenue"] == _invoice_total(client, auth, second)
    assert both["total_revenue"] == one["total_revenue"] + other["total_revenue"]
    this_month = next(p for p in one["points"] if p["period"] == current_period())
    assert this_month["room_revenue"] == 3_000_000
