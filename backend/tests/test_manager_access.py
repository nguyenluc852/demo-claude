from typing import Any
from unittest.mock import AsyncMock

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from motor.motor_asyncio import AsyncIOMotorCollection

from app.common.periods import current_period
from app.core.constants import (
    AuthScheme,
    Collection,
    Field,
    Header,
    InvoiceStatus,
    LeadStatus,
    NoticeStatus,
    Route,
    UserRole,
)
from app.schemas.move_out import MoveOutInput
from app.services.building import building_service
from app.services.move_out import move_out_service
from app.services.user import user_service
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, API
from tests.factories import (
    building_services,
    create_building,
    create_contract,
    create_room,
    save_reading,
)

Headers = dict[str, str]


def manager(client: TestClient, auth: Headers) -> tuple[str, Headers]:
    credentials = {"email": "manager@example.com", "password": ADMIN_PASSWORD}
    user = client.post(
        f"{API}{Route.USERS}", headers=auth, json={"username": "manager", **credentials}
    ).json()["data"]
    login = client.post(f"{API}{Route.AUTH_LOGIN}", json=credentials).json()["data"]
    return f"{API}{Route.USER_DETAIL.format(user_id=user['id'])}", {
        Header.AUTHORIZATION: f"{AuthScheme.BEARER} {login['access_token']}"
    }


def test_grants(client: TestClient, auth: Headers) -> None:
    url, headers = manager(client, auth)
    first, second = [create_building(client, auth, name)["id"] for name in ("A1", "B2")]
    grants = [{"building_id": first, "access": "edit"}]

    def current() -> Any:
        return client.get(f"{API}{Route.AUTH_ME}", headers=headers).json()["data"][
            "building_access"
        ]

    assert current() == []
    payload = {"building_access": grants}
    assert client.patch(url, headers=headers, json=payload).status_code == 403
    assert client.patch(url, headers=auth, json=payload).status_code == 200
    assert current() == grants
    assert client.patch(url, headers=auth, json={"email_verified": False}).status_code == 200
    for invalid, code in (
        (grants + [{"building_id": first.upper(), "access": "edit"}], 422),
        ([{"building_id": first, "access": "view"}], 422),
        ([{"building_id": "bad", "access": "edit"}], 422),
        ([{"building_id": str(ObjectId()), "access": "edit"}], 404),
    ):
        assert (
            client.patch(url, headers=auth, json={"building_access": invalid}).status_code == code
        )
    assert (
        client.patch(url, headers=auth, json={"role": UserRole.ADMIN, **payload}).status_code == 422
    )
    assert current() == grants

    both = [*grants, {"building_id": second, "access": "edit"}]
    assert client.patch(url, headers=auth, json={"building_access": both}).status_code == 200
    assert current() == both
    assert create_room(client, headers, building_id=first)["building_id"] == first
    assert create_room(client, headers, building_id=second)["building_id"] == second

    switched = both[1:]
    assert client.patch(url, headers=auth, json={"building_access": switched}).status_code == 200
    assert current() == switched
    assert client.get(f"{API}{Route.ROOMS}", headers=headers,
                      params={"building_id": first}).status_code == 403
    room = create_room(client, headers, room_number="102", building_id=second)
    assert room["building_id"] == second

    assert client.patch(url, headers=auth, json={"building_access": []}).status_code == 200
    assert current() == []
    assert client.patch(url, headers=auth, json=payload).status_code == 200
    assert client.patch(url, headers=auth, json={"role": UserRole.TENANT}).status_code == 200
    assert current() == []


Row = dict[str, Any]


@pytest.fixture
def properties(client: TestClient, auth: Headers, mongo_database: Any) -> list[Row]:
    rows = []
    portal: Any = client.portal
    for i in range(3):
        key = create_building(client, auth, f"Block {i}")["id"]
        room = create_room(client, auth, building_id=key)
        contract = create_contract(client, auth, room["id"], tenant_email=f"tenant{i}@example.com")
        meter = save_reading(client, auth, room["id"], current_period(), 10, 10).json()["data"]
        invoice = client.get(
            f"{API}{Route.INVOICE_DETAIL.format(invoice_id=meter['invoice_id'])}", headers=auth
        ).json()["data"]
        notice = portal.call(
            move_out_service.submit, contract["id"], MoveOutInput(move_out_date="2099-01-01")
        )
        lead = {"name": "Visitor", "phone": "0912345678", "room_id": room["id"]}
        assert client.post(f"{API}{Route.PUBLIC_LEADS}", json=lead).status_code == 201
        lead_id = mongo_database[Collection.LEADS].find_one({"room_id": room["id"]})["_id"]
        rows.append(
            dict(
                key=key,
                room=room,
                contract=contract,
                invoice=invoice,
                notice=notice.id,
                lead=str(lead_id),
                services=building_services(client, auth, key),
            )
        )
    return rows


def assign(client: TestClient, auth: Headers, url: str, rows: list[Row]) -> None:
    grants = [{"building_id": row["key"], "access": "edit"} for row in rows]
    assert client.patch(url, headers=auth, json={"building_access": grants}).status_code == 200


def seed_legacy_grants(database: Any, url: str, rows: list[Row]) -> None:
    grants = [
        {"building_id": row["key"], "access": "view" if i == 1 else "edit"}
        for i, row in enumerate(rows)
    ]
    database[Collection.USERS].update_one(
        {"_id": ObjectId(url.rsplit("/", 1)[1])}, {"$set": {"building_access": grants}}
    )


def test_manager_manages_only_tenants_in_assigned_buildings(
    client: TestClient, auth: Headers, properties: list[Row]
) -> None:
    url, headers = manager(client, auth)
    users_url = f"{API}{Route.USERS}"
    assert client.get(users_url, headers=headers).json()["meta"]["total"] == 0
    own, other = properties[:2]
    assign(client, auth, url, [own])

    accounts = client.get(users_url, headers=auth).json()["data"]
    by_contract = {account["contract_id"]: account for account in accounts}
    tenant = by_contract[own["contract"]["id"]]
    outside = by_contract[other["contract"]["id"]]
    admin = next(account for account in accounts if account["role"] == UserRole.ADMIN)

    page = client.get(users_url, headers=headers, params={"size": 1}).json()
    assert page["meta"]["total"] == 1
    assert [(row["id"], row["building_id"]) for row in page["data"]] == [(tenant["id"], own["key"])]

    def detail(user: Row) -> str:
        return f"{API}{Route.USER_DETAIL.format(user_id=user['id'])}"

    for user in (outside, admin):
        assert client.patch(
            detail(user), headers=headers, json={"email_verified": True}
        ).status_code == 404
        assert client.delete(detail(user), headers=headers).status_code == 404
    assert client.patch(
        detail(tenant), headers=headers, json={"role": UserRole.ADMIN}
    ).status_code == 403
    changed = client.patch(detail(tenant), headers=headers, json={"email_verified": True})
    assert changed.status_code == 200 and changed.json()["data"]["email_verified"] is True

    assign(client, auth, url, [other])
    assert client.delete(detail(tenant), headers=headers).status_code == 404
    assert client.delete(detail(outside), headers=headers).status_code == 204
    assert client.get(users_url, headers=headers).json()["meta"]["total"] == 0
    path = Route.CONTRACT_DETAIL.format(contract_id=other["contract"]["id"])
    assert client.get(f"{API}{path}", headers=headers).status_code == 200


def test_scoped_lists(
    client: TestClient, auth: Headers, properties: list[Row], mongo_database: Any
) -> None:
    url, headers = manager(client, auth)
    for room_id in (None, "bad"):
        lead = {"name": "Visitor", "phone": "0912345678", "room_id": room_id}
        assert client.post(f"{API}{Route.PUBLIC_LEADS}", json=lead).status_code == 201
    assert client.get(f"{API}{Route.LEADS}", headers=auth).json()["meta"]["total"] == 5
    for count in (0, 1, 2, 3, 0):
        rows = properties[:count]
        seed_legacy_grants(mongo_database, url, rows)
        keys = {r["key"] for r in rows}
        paths = (
            Route.ROOMS,
            Route.BUILDINGS,
            Route.ROOMS_GRID,
            Route.CONTRACTS,
            Route.METERS,
            Route.INVOICES,
            Route.SERVICES,
            Route.MOVE_OUT_NOTICES,
            Route.LEADS,
        )
        for path in paths:
            page = client.get(f"{API}{path}", headers=headers, params={"size": 1}).json()
            expected = sum(len(r["services"]) for r in rows) if path == Route.SERVICES else count
            assert page["meta"]["total"] == expected, path
            field = "id" if path == Route.BUILDINGS else "building_id"
            assert all(item[field] in keys for item in page["data"]), path
            if count:
                selected = client.get(
                    f"{API}{path}", headers=headers, params={"building_id": rows[0]["key"].upper()}
                ).json()
                assert {item[field] for item in selected["data"]} == {rows[0]["key"]}
        summary = client.get(f"{API}{Route.DASHBOARD_SUMMARY}", headers=headers).json()["data"]
        assert (
            summary["total_rooms"]
            == summary["active_contracts"]
            == summary["unpaid_invoices"]
            == count
        )
        revenue = client.get(f"{API}{Route.DASHBOARD_REVENUE}", headers=headers).json()["data"]
        assert revenue["total_revenue"] == sum(r["invoice"]["total"] for r in rows)
        if count < 3:
            for path in (*paths, Route.DASHBOARD_SUMMARY, Route.DASHBOARD_REVENUE):
                assert (
                    client.get(
                        f"{API}{path}",
                        headers=headers,
                        params={"building_id": properties[-1]["key"]},
                    ).status_code
                    == 403
                ), path


@pytest.fixture
def mail(monkeypatch: pytest.MonkeyPatch, properties: list[Row]) -> AsyncMock:
    spy = AsyncMock()
    monkeypatch.setattr("app.services.auth.send_email", spy)
    monkeypatch.setattr("app.services.invoice.send_email", spy)
    return spy


def snapshot(db: Any) -> dict[str, Any]:
    return {
        name: list(db[name].find({}).sort("_id", 1))
        for name in (
            Collection.ROOMS,
            Collection.CONTRACTS,
            Collection.USERS,
            Collection.METER_READINGS,
            Collection.INVOICES,
            Collection.RESIDENTS,
            Collection.VEHICLES,
            Collection.SERVICES,
            Collection.LEADS,
            Collection.MOVE_OUT_NOTICES,
        )
    }


def test_details_and_writes(
    client: TestClient, auth: Headers, properties: list[Row], mongo_database: Any, mail: AsyncMock
) -> None:
    url, headers = manager(client, auth)
    seed_legacy_grants(mongo_database, url, properties[:2])
    first = properties[0]
    detail = f"{API}{Route.ROOM_DETAIL.format(room_id=first['room']['id'])}"
    assert client.patch(detail, headers=headers, json={"room_number": "202"}).status_code == 200
    assert (
        client.patch(
            detail, headers=headers, json={"building_id": properties[1]["key"]}
        ).status_code
        == 403
    )
    before = snapshot(mongo_database)
    for row, code in ((properties[1], 403), (properties[2], 404)):
        rid = row["room"]["id"]
        cid = row["contract"]["id"]
        iid = row["invoice"]["id"]
        room = Route.ROOM_DETAIL.format(room_id=rid)
        contract = Route.CONTRACT_DETAIL.format(contract_id=cid)
        invoice = Route.INVOICE_DETAIL.format(invoice_id=iid)
        service = Route.SERVICE_DETAIL.format(service_id=row["services"][0]["id"])
        lead = Route.LEAD_DETAIL.format(lead_id=row["lead"])
        notice = Route.MOVE_OUT_NOTICE_DETAIL.format(notice_id=row["notice"])
        residents = Route.CONTRACT_RESIDENTS.format(contract_id=cid)
        vehicles = Route.CONTRACT_VEHICLES.format(contract_id=cid)
        resident = Route.CONTRACT_RESIDENT_DETAIL.format(contract_id=cid, resident_id=ObjectId())
        vehicle = Route.CONTRACT_VEHICLE_DETAIL.format(contract_id=cid, vehicle_id=ObjectId())
        reads = [
            room,
            contract,
            invoice,
            residents,
            vehicles,
            Route.CONTRACT_DOCUMENT.format(contract_id=cid),
            Route.INVOICE_PDF.format(invoice_id=iid),
        ]
        for path in reads:
            assert client.get(f"{API}{path}", headers=headers).status_code == (
                200 if code == 403 else 404
            ), path
        for path in (room, contract, service, lead, resident, vehicle):
            assert client.delete(f"{API}{path}", headers=headers).status_code == code, path
        for path, payload in (
            (room, {"room_number": "404"}),
            (contract, {"tenant_name": "Other"}),
            (invoice, {"status": InvoiceStatus.PAID}),
            (Route.INVOICE_PAYMENT.format(invoice_id=iid), {"paid_amount": 1}),
            (service, {"unit_price": 2}),
            (lead, {"status": LeadStatus.CLOSED}),
            (notice, {"status": NoticeStatus.SEEN}),
            (resident, {"full_name": "Other"}),
            (vehicle, {"plate": "30A12345"}),
        ):
            assert (
                client.patch(f"{API}{path}", headers=headers, json=payload).status_code == code
            ), path
        for path, body in (
            (Route.CONTRACTS, row["contract"]),
            (Route.AUTH_RESEND_VERIFICATION, {"email": row["contract"]["tenant_email"]}),
            (residents, {"full_name": "New", "id_card": "00123456"}),
            (vehicles, {"plate": "30A12345"}),
            (Route.INVOICE_SEND.format(invoice_id=iid), {}),
            (
                Route.CONTRACT_FINAL_INVOICE.format(contract_id=cid),
                {"move_out_date": "2026-01-10", "water_new": 20, "electric_new": 20},
            ),
        ):
            assert client.post(f"{API}{path}", headers=headers, json=body).status_code == code, path
        assert save_reading(client, headers, rid, current_period(), 20, 20).status_code == code
        for path, item in ((Route.ROOMS, row["room"]), (Route.SERVICES, row["services"][0])):
            assert client.post(f"{API}{path}", headers=headers, json=item).status_code == 403
    assert snapshot(mongo_database) == before
    mail.assert_not_awaited()
    assign(client, auth, url, [])
    for path in (
        detail,
        f"{API}{Route.CONTRACT_DOCUMENT.format(contract_id=first['contract']['id'])}",
        f"{API}{Route.INVOICE_PDF.format(invoice_id=first['invoice']['id'])}",
    ):
        assert client.get(path, headers=headers).status_code == 404


def test_foreign_children(client: TestClient, auth: Headers, properties: list[Row]) -> None:
    url, headers = manager(client, auth)
    assign(client, auth, url, properties[:1])
    own = properties[0]["contract"]["id"]
    other = properties[2]["contract"]["id"]
    for path, body in (
        (Route.CONTRACT_RESIDENTS, {"full_name": "Other", "id_card": "12345"}),
        (Route.CONTRACT_VEHICLES, {"plate": "30A12345"}),
    ):
        child = client.post(
            f"{API}{path.format(contract_id=other)}", headers=auth, json=body
        ).json()["data"]
        wrong = f"{API}{path.format(contract_id=own)}/{child['id']}"
        assert client.patch(wrong, headers=headers, json=body).status_code == 404
        assert client.delete(wrong, headers=headers).status_code == 404


def test_provisioning_denials(
    client: TestClient,
    auth: Headers,
    properties: list[Row],
    mongo_database: Any,
    mail: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url, headers = manager(client, auth)
    seed_legacy_grants(mongo_database, url, properties[:2])
    first = properties[0]
    empty = create_room(client, auth, "303", building_id=first["key"])
    detail = f"{API}{Route.CONTRACT_DETAIL.format(contract_id=first['contract']['id'])}"
    before = snapshot(mongo_database)

    def denied(email: str, code: int) -> None:
        payload = {**first["contract"], "tenant_email": email, "room_id": empty["id"]}
        assert (
            client.post(f"{API}{Route.CONTRACTS}", headers=headers, json=payload).status_code
            == code
        )
        assert (
            client.patch(
                detail, headers=headers, json={"tenant_email": email, "tenant_name": "Test"}
            ).status_code
            == code
        )
        assert snapshot(mongo_database) == before
        mail.assert_not_awaited()

    for staff in (ADMIN_EMAIL, "manager@example.com"):
        denied(staff, 409)
    for row in properties[1:]:
        denied(row["contract"]["tenant_email"], 403)
    # Simulate an account appearing between the preflight and the guarded bind.
    original = user_service.tenant_candidate
    calls = 0

    async def race(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        return await original(*args, **kwargs) if calls % 2 else {"role": UserRole.TENANT}

    monkeypatch.setattr(user_service, "tenant_candidate", race)
    denied("race@example.com", 409)


def test_legacy_resolution(
    client: TestClient, auth: Headers, properties: list[Row], mongo_database: Any
) -> None:
    url, headers = manager(client, auth)
    first, second, third = properties
    assign(client, auth, url, [first])
    db = mongo_database
    for name in (
        Collection.CONTRACTS,
        Collection.INVOICES,
        Collection.METER_READINGS,
        Collection.MOVE_OUT_NOTICES,
    ):
        db[name].update_many({"building_id": first["key"]}, {"$unset": {"building_id": ""}})
    # Contradictory snapshots and rows with no usable parent remain admin-only.
    db[Collection.INVOICES].update_one(
        {"building_id": second["key"]}, {"$set": {"building_id": first["key"]}}
    )
    db[Collection.CONTRACTS].update_one(
        {"building_id": third["key"]},
        {"$unset": {"building_id": ""}, "$set": {"room_id": str(ObjectId())}},
    )
    portal: Any = client.portal
    for _ in range(2):
        portal.call(building_service.ensure_default)
        for path in (Route.CONTRACTS, Route.INVOICES, Route.METERS, Route.MOVE_OUT_NOTICES):
            data = client.get(f"{API}{path}", headers=headers).json()["data"]
            assert [item["building_id"] for item in data] == [first["key"]]
        for path in (
            Route.CONTRACT_DETAIL.format(contract_id=third["contract"]["id"]),
            Route.INVOICE_DETAIL.format(invoice_id=second["invoice"]["id"]),
        ):
            assert client.get(f"{API}{path}", headers=headers).status_code == 404
            assert client.get(f"{API}{path}", headers=auth).status_code == 200
        assert db[Collection.METER_READINGS].count_documents({"building_id": first["key"]}) == 1


def test_lead_follows_current_room(client: TestClient, auth: Headers, mongo_database: Any) -> None:
    url, headers = manager(client, auth)
    here, there = [create_building(client, auth, label)["id"] for label in ("Here", "There")]
    assign(client, auth, url, [{"key": here}])
    room = create_room(client, headers, building_id=here)
    form = {"name": "Visitor", "phone": "0912345678", "room_id": room["id"].upper()}
    assert client.post(f"{API}{Route.PUBLIC_LEADS}", json=form).status_code == 201
    lead = client.get(f"{API}{Route.LEADS}", headers=headers).json()["data"][0]
    detail = f"{API}{Route.LEAD_DETAIL.format(lead_id=lead['id'])}"
    assert (
        client.patch(detail, headers=headers, json={"status": LeadStatus.CONTACTED}).status_code
        == 200
    )
    move = f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}"
    assert client.patch(move, headers=auth, json={"building_id": there}).status_code == 200
    assert client.get(f"{API}{Route.LEADS}", headers=headers).json()["meta"]["total"] == 0
    before = mongo_database[Collection.LEADS].find_one({Field.ID: ObjectId(lead["id"])})
    denied = client.patch(detail, headers=headers, json={Field.STATUS: LeadStatus.CLOSED})
    assert denied.status_code == 404
    assert client.delete(detail, headers=headers).status_code == 404
    assert mongo_database[Collection.LEADS].find_one({Field.ID: ObjectId(lead["id"])}) == before
    assert client.delete(move, headers=auth).status_code == 204
    assign(client, auth, url, [{"key": there}])
    assert client.delete(detail, headers=headers).status_code == 404
    assert mongo_database[Collection.LEADS].count_documents({}) == 1
    assert client.delete(detail, headers=auth).status_code == 204


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_room_move_cannot_cross_an_in_flight_lead_write(
    client: TestClient, auth: Headers, mongo_database: Any, monkeypatch: pytest.MonkeyPatch,
    method: str,
) -> None:
    url, headers = manager(client, auth)
    here, there = [create_building(client, auth, name)["id"] for name in ("Here", "There")]
    assign(client, auth, url, [{"key": here}])
    room = create_room(client, auth, building_id=here)
    room_url = f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}"
    form = {"name": "Visitor", "phone": "0912345678", Field.ROOM_ID: room["id"]}
    assert client.post(f"{API}{Route.PUBLIC_LEADS}", json=form).status_code == 201
    leads = mongo_database[Collection.LEADS]
    before = leads.find_one({Field.ROOM_ID: room["id"]})
    detail = f"{API}{Route.LEAD_DETAIL.format(lead_id=before[Field.ID])}"
    move_codes: list[int] = []
    operation = "find_one_and_update" if method == "PATCH" else "delete_one"
    real_write = getattr(AsyncIOMotorCollection, operation)

    async def write_with_room_move(
        collection: AsyncIOMotorCollection[dict[str, Any]], *args: Any, **kwargs: Any
    ) -> Any:
        if collection.name == Collection.LEADS:
            async with AsyncClient(
                transport=ASGITransport(app=client.app), base_url="http://testserver"
            ) as other:
                move = await other.patch(room_url, headers=auth, json={Field.BUILDING_ID: there})
                move_codes.append(move.status_code)
        return await real_write(collection, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(AsyncIOMotorCollection, operation, write_with_room_move)
        payload = {Field.STATUS: LeadStatus.CONTACTED} if method == "PATCH" else None
        response = client.request(method, detail, headers=headers, json=payload)

    assert move_codes == [409]
    after = leads.find_one({Field.ID: before[Field.ID]})
    if method == "PATCH":
        assert response.status_code == 200
        assert response.json()["data"][Field.BUILDING_ID] == here
        assert after == {**before, Field.STATUS: LeadStatus.CONTACTED}
    else:
        assert response.status_code == 204
        assert after is None
    assert client.patch(room_url, headers=auth, json={Field.BUILDING_ID: there}).status_code == 200


def test_editor_can_sign_and_bill(
    client: TestClient, auth: Headers, properties: list[Row], mail: AsyncMock
) -> None:
    url, headers = manager(client, auth)
    assign(client, auth, url, properties[:1])
    room = create_room(client, headers, "102", building_id=properties[0]["key"])
    contract = create_contract(client, headers, room["id"], tenant_email="new@example.com")
    assert contract["building_id"] == properties[0]["key"]
    assert (
        client.post(
            f"{API}{Route.AUTH_RESEND_VERIFICATION}",
            headers=headers,
            json={"email": contract["tenant_email"]},
        ).status_code
        == 200
    )
    meter = save_reading(client, headers, room["id"], current_period(), 12, 18).json()["data"]
    send = Route.INVOICE_SEND.format(invoice_id=meter["invoice_id"])
    assert client.post(f"{API}{send}", headers=headers).status_code == 200
    pay = Route.INVOICE_PAYMENT.format(invoice_id=meter["invoice_id"])
    assert (
        client.patch(f"{API}{pay}", headers=headers, json={"paid_amount": 1000}).status_code == 200
    )
    assert mail.await_count == 4
