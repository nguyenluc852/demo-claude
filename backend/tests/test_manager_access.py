from typing import Any

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.common.periods import current_period
from app.core.constants import AuthScheme, Collection, Header, Route, UserRole
from app.schemas.move_out import MoveOutInput
from app.services.move_out import move_out_service
from tests.conftest import ADMIN_PASSWORD, API
from tests.factories import building_services, create_building, create_contract, create_room, save_reading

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
    grants = [{"building_id": first, "access": "edit"}, {"building_id": second, "access": "view"}]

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
    for key, code in (("bad", 422), (first.upper(), 422), (str(ObjectId()), 404)):
        invalid = [grants[0], {"building_id": key, "access": "view"}]
        assert (
            client.patch(url, headers=auth, json={"building_access": invalid}).status_code == code
        )
    assert (
        client.patch(url, headers=auth, json={"role": UserRole.ADMIN, **payload}).status_code == 422
    )
    assert current() == grants
    assert client.patch(url, headers=auth, json={"building_access": []}).status_code == 200
    assert current() == []
    assert client.patch(url, headers=auth, json=payload).status_code == 200
    assert client.patch(url, headers=auth, json={"role": UserRole.TENANT}).status_code == 200
    assert current() == []

Row = dict[str,Any]

@pytest.fixture
def properties(client:TestClient,auth:Headers,mongo_database:Any)->list[Row]:
    rows = []
    portal:Any = client.portal
    for i in range(3):
        key = create_building(client,auth,f"Block {i}")["id"]
        room = create_room(client,auth,building_id=key)
        contract = create_contract(client,auth,room["id"],tenant_email=f"tenant{i}@example.com")
        meter = save_reading(client,auth,room["id"],current_period(),10,10).json()["data"]
        invoice = client.get(f"{API}{Route.INVOICE_DETAIL.format(invoice_id=meter['invoice_id'])}",headers=auth).json()["data"]
        notice = portal.call(move_out_service.submit,contract["id"],MoveOutInput(move_out_date="2099-01-01"))
        lead = {"name":"Visitor","phone":"0912345678","room_id":room["id"]}
        assert client.post(f"{API}{Route.PUBLIC_LEADS}",json=lead).status_code == 201
        lead_id = mongo_database[Collection.LEADS].find_one({"room_id":room["id"]})["_id"]
        rows.append(dict(key=key,room=room,contract=contract,invoice=invoice,notice=notice.id,lead=str(lead_id),services=building_services(client,auth,key)))
    return rows


def assign(client:TestClient,auth:Headers,url:str,rows:list[Row])->None:
    grants = [{"building_id":row["key"],"access":"view" if i==1 else "edit"} for i,row in enumerate(rows)]
    assert client.patch(url,headers=auth,json={"building_access":grants}).status_code == 200


def test_scoped_lists(client:TestClient,auth:Headers,properties:list[Row])->None:
    url,headers = manager(client,auth)
    for room_id in (None,"bad"):
        lead = {"name":"Visitor","phone":"0912345678","room_id":room_id}
        assert client.post(f"{API}{Route.PUBLIC_LEADS}",json=lead).status_code == 201
    assert client.get(f"{API}{Route.LEADS}",headers=auth).json()["meta"]["total"] == 5
    for count in (0,1,2,3,0):
        rows = properties[:count]
        assign(client,auth,url,rows)
        keys = {r["key"] for r in rows}
        paths = (Route.ROOMS,Route.BUILDINGS,Route.ROOMS_GRID,Route.CONTRACTS,Route.METERS,Route.INVOICES,Route.SERVICES,Route.MOVE_OUT_NOTICES,Route.LEADS)
        for path in paths:
            page = client.get(f"{API}{path}",headers=headers,params={"size":1}).json()
            expected = sum(len(r["services"]) for r in rows) if path == Route.SERVICES else count
            assert page["meta"]["total"] == expected,path
            field = "id" if path==Route.BUILDINGS else "building_id"
            assert all(item[field] in keys for item in page["data"]),path
            if count:
                selected = client.get(f"{API}{path}",headers=headers,params={"building_id":rows[0]["key"].upper()}).json()
                assert {item[field] for item in selected["data"]} == {rows[0]["key"]}
        summary = client.get(f"{API}{Route.DASHBOARD_SUMMARY}",headers=headers).json()["data"]
        assert summary["total_rooms"] == summary["active_contracts"] == summary["unpaid_invoices"] == count
        revenue = client.get(f"{API}{Route.DASHBOARD_REVENUE}",headers=headers).json()["data"]
        assert revenue["total_revenue"] == sum(r["invoice"]["total"] for r in rows)
        if count<3:
            for path in (*paths,Route.DASHBOARD_SUMMARY,Route.DASHBOARD_REVENUE):
                assert client.get(f"{API}{path}",headers=headers,params={"building_id":properties[-1]["key"]}).status_code == 403,path
