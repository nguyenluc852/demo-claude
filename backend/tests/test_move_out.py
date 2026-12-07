"""Move-out notices: the tenant gives one, staff read and acknowledge them."""

from datetime import datetime, timedelta
from typing import Any

from fastapi import status
from fastapi.testclient import TestClient

from app.core.constants import (
    AuthScheme,
    Business,
    Collection,
    ContractStatus,
    Field,
    Header,
    Limits,
    NoticeStatus,
    QueryParam,
    Route,
)
from app.core.messages import ErrorMessage
from tests.conftest import API
from tests.factories import create_building, create_contract, create_room

PHONE = "0912345678"  # the factory's default tenant phone, which is the first password
REASON = "Chuyen cong tac"


def _day(offset: int) -> str:
    """A local calendar day relative to today, as the API exchanges it."""
    return (datetime.now().date() + timedelta(days=offset)).strftime(Business.DATE_FORMAT)


def _url(route: str, **ids: str) -> str:
    return f"{API}{route.format(**ids)}"


def _tenant(
    client: TestClient,
    mongo_database: Any,
    auth: dict[str, str],
    email: str,
    room: str,
    building_id: str | None = None,
) -> tuple[dict[str, str], str]:
    """Sign a contract and log its tenant in; returns (auth header, contract id)."""
    room_doc = create_room(client, auth, room_number=room, building_id=building_id)
    contract = create_contract(
        client, auth, room_doc["id"], tenant_email=email, tenant_name=f"Khach {room}"
    )
    mongo_database[Collection.USERS].update_one(
        {Field.EMAIL: email}, {"$set": {"email_verified": True}}
    )
    login = client.post(f"{API}{Route.AUTH_LOGIN}", json={"email": email, "password": PHONE})
    token = login.json()["data"]["access_token"]
    return {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}, contract["id"]


def _give_notice(
    client: TestClient, tenant: dict[str, str], offset: int = 40, reason: str | None = REASON
) -> Any:
    return client.put(
        _url(Route.TENANT_MOVE_OUT),
        json={"move_out_date": _day(offset), "reason": reason},
        headers=tenant,
    )


def test_tenant_submits_and_reads_their_notice(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, contract_id = _tenant(client, mongo_database, auth, "a@example.com", "101")
    assert client.get(_url(Route.TENANT_MOVE_OUT), headers=tenant).json() == {"data": None}

    response = _give_notice(client, tenant)

    assert response.status_code == status.HTTP_200_OK, response.text
    notice = response.json()["data"]
    assert notice["contract_id"] == contract_id
    assert notice["move_out_date"] == _day(40)
    assert notice["reason"] == REASON
    assert notice["status"] == NoticeStatus.NEW
    assert notice["short_notice"] is False
    assert notice["room_number"] == "101"
    assert notice["tenant_name"] == "Khach 101"
    assert notice["tenant_phone"] == PHONE

    read = client.get(_url(Route.TENANT_MOVE_OUT), headers=tenant).json()["data"]
    assert read == notice


def test_notice_under_thirty_days_is_flagged_short(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, _ = _tenant(client, mongo_database, auth, "a@example.com", "101")

    short = _give_notice(client, tenant, offset=10)
    assert short.status_code == status.HTTP_200_OK
    assert short.json()["data"]["short_notice"] is True

    edge = _give_notice(client, tenant, offset=Limits.SHORT_NOTICE_DAYS)
    assert edge.json()["data"]["short_notice"] is False


def test_moving_out_today_is_allowed(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, _ = _tenant(client, mongo_database, auth, "a@example.com", "101")
    response = _give_notice(client, tenant, offset=0, reason=None)
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["data"]["reason"] is None


def test_tenant_can_edit_and_withdraw(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, _ = _tenant(client, mongo_database, auth, "a@example.com", "101")
    first = _give_notice(client, tenant).json()["data"]
    seen = client.patch(
        _url(Route.MOVE_OUT_NOTICE_DETAIL, notice_id=first["id"]),
        json={"status": NoticeStatus.SEEN},
        headers=auth,
    )
    assert seen.json()["data"]["status"] == NoticeStatus.SEEN

    edited = _give_notice(client, tenant, offset=50).json()["data"]

    assert edited["id"] == first["id"]
    assert edited["move_out_date"] == _day(50)
    assert edited["status"] == NoticeStatus.NEW
    assert edited["created_at"] == first["created_at"]
    assert mongo_database[Collection.MOVE_OUT_NOTICES].count_documents({}) == 1

    gone = client.delete(_url(Route.TENANT_MOVE_OUT), headers=tenant)
    assert gone.status_code == status.HTTP_204_NO_CONTENT
    assert client.get(_url(Route.TENANT_MOVE_OUT), headers=tenant).json() == {"data": None}
    # Withdrawing again is harmless: the end state is already "no notice".
    again = client.delete(_url(Route.TENANT_MOVE_OUT), headers=tenant)
    assert again.status_code == status.HTTP_204_NO_CONTENT


def test_past_move_out_date_is_rejected(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, _ = _tenant(client, mongo_database, auth, "a@example.com", "101")

    assert _give_notice(client, tenant, offset=-1).status_code == 422
    for bad in ("2026-1-5", "05/01/2027", "2027-02-30", ""):
        response = client.put(
            _url(Route.TENANT_MOVE_OUT), json={"move_out_date": bad}, headers=tenant
        )
        assert response.status_code == 422, bad
    too_long = "x" * (Limits.TEXT_MAX + 1)
    assert _give_notice(client, tenant, reason=too_long).status_code == 422
    assert mongo_database[Collection.MOVE_OUT_NOTICES].count_documents({}) == 0


def test_ended_contract_cannot_give_notice(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, contract_id = _tenant(client, mongo_database, auth, "a@example.com", "101")
    _give_notice(client, tenant)
    ended = client.patch(
        _url(Route.CONTRACT_DETAIL, contract_id=contract_id),
        json={"status": ContractStatus.TERMINATED},
        headers=auth,
    )
    assert ended.status_code == status.HTTP_200_OK

    blocked = _give_notice(client, tenant, offset=60)
    assert blocked.status_code == status.HTTP_403_FORBIDDEN
    assert blocked.json()["error"]["message"] == ErrorMessage.CONTRACT_NOT_EDITABLE
    withdraw = client.delete(_url(Route.TENANT_MOVE_OUT), headers=tenant)
    assert withdraw.status_code == status.HTTP_403_FORBIDDEN
    # Reading stays open, and the notice is untouched.
    read = client.get(_url(Route.TENANT_MOVE_OUT), headers=tenant)
    assert read.status_code == status.HTTP_200_OK
    assert read.json()["data"]["move_out_date"] == _day(40)


def test_tenant_only_reaches_their_own_notice(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    alice, alice_contract = _tenant(client, mongo_database, auth, "a@example.com", "101")
    bob, bob_contract = _tenant(client, mongo_database, auth, "b@example.com", "102")
    _give_notice(client, bob)

    assert client.get(_url(Route.TENANT_MOVE_OUT), headers=alice).json() == {"data": None}
    client.delete(_url(Route.TENANT_MOVE_OUT), headers=alice)

    # A contract id smuggled into the body is ignored.
    mine = client.put(
        _url(Route.TENANT_MOVE_OUT),
        json={"move_out_date": _day(45), "contract_id": bob_contract},
        headers=alice,
    ).json()["data"]
    assert mine["contract_id"] == alice_contract

    bobs = client.get(_url(Route.TENANT_MOVE_OUT), headers=bob).json()["data"]
    assert bobs["contract_id"] == bob_contract
    assert bobs["move_out_date"] == _day(40)


def test_staff_lists_notices_with_room_and_building(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    other = create_building(client, auth, name="Toa B")
    alice, _ = _tenant(client, mongo_database, auth, "a@example.com", "101")
    bob, _ = _tenant(client, mongo_database, auth, "b@example.com", "201", other["id"])
    _give_notice(client, alice)
    bobs = _give_notice(client, bob).json()["data"]
    client.patch(
        _url(Route.MOVE_OUT_NOTICE_DETAIL, notice_id=bobs["id"]),
        json={"status": NoticeStatus.SEEN},
        headers=auth,
    )

    listed = client.get(_url(Route.MOVE_OUT_NOTICES), headers=auth)
    assert listed.status_code == status.HTTP_200_OK
    body = listed.json()
    assert body["meta"]["total"] == 2
    by_room = {row["room_number"]: row for row in body["data"]}
    assert by_room["201"]["building_id"] == other["id"]
    assert by_room["201"]["tenant_name"] == "Khach 201"
    assert by_room["101"]["building_id"] != other["id"]

    in_b = client.get(
        _url(Route.MOVE_OUT_NOTICES),
        params={QueryParam.BUILDING_ID: other["id"].upper()},
        headers=auth,
    ).json()["data"]
    assert [row["room_number"] for row in in_b] == ["201"]

    fresh = client.get(
        _url(Route.MOVE_OUT_NOTICES), params={QueryParam.STATUS: NoticeStatus.NEW}, headers=auth
    ).json()["data"]
    assert [row["room_number"] for row in fresh] == ["101"]

    assert client.get(_url(Route.MOVE_OUT_NOTICES)).status_code == status.HTTP_401_UNAUTHORIZED
    forbidden = client.get(_url(Route.MOVE_OUT_NOTICES), headers=alice)
    assert forbidden.status_code == status.HTTP_403_FORBIDDEN


def test_staff_marks_a_notice_seen(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, _ = _tenant(client, mongo_database, auth, "a@example.com", "101")
    notice = _give_notice(client, tenant).json()["data"]

    seen = client.patch(
        _url(Route.MOVE_OUT_NOTICE_DETAIL, notice_id=notice["id"].upper()),
        json={"status": NoticeStatus.SEEN},
        headers=auth,
    )
    assert seen.status_code == status.HTTP_200_OK
    assert seen.json()["data"]["status"] == NoticeStatus.SEEN

    odd = client.patch(
        _url(Route.MOVE_OUT_NOTICE_DETAIL, notice_id=notice["id"]),
        json={"status": "archived"},
        headers=auth,
    )
    assert odd.status_code == 422

    missing = client.patch(
        _url(Route.MOVE_OUT_NOTICE_DETAIL, notice_id="6a8697eaac0cb310611df81d"),
        json={"status": NoticeStatus.SEEN},
        headers=auth,
    )
    assert missing.status_code == status.HTTP_404_NOT_FOUND
    assert missing.json()["error"]["message"] == ErrorMessage.MOVE_OUT_NOTICE_NOT_FOUND

    tenant_patch = client.patch(
        _url(Route.MOVE_OUT_NOTICE_DETAIL, notice_id=notice["id"]),
        json={"status": NoticeStatus.SEEN},
        headers=tenant,
    )
    assert tenant_patch.status_code == status.HTTP_403_FORBIDDEN


def test_deleting_a_contract_removes_its_notice(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, contract_id = _tenant(client, mongo_database, auth, "a@example.com", "101")
    _give_notice(client, tenant)

    deleted = client.delete(_url(Route.CONTRACT_DETAIL, contract_id=contract_id), headers=auth)

    assert deleted.status_code == status.HTTP_204_NO_CONTENT
    assert mongo_database[Collection.MOVE_OUT_NOTICES].count_documents({}) == 0


def _public_rooms(client: TestClient) -> dict[str, dict[str, Any]]:
    rows = client.get(f"{API}{Route.PUBLIC_ROOMS}").json()["data"]
    return {row["room_number"]: row for row in rows}


def test_homepage_offers_vacant_rooms_and_rooms_freeing_up_soon(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    create_room(client, auth, room_number="100")  # vacant
    soon, _ = _tenant(client, mongo_database, auth, "a@example.com", "101")
    later, _ = _tenant(client, mongo_database, auth, "b@example.com", "102")
    _tenant(client, mongo_database, auth, "c@example.com", "103")  # no notice at all
    _give_notice(client, soon, offset=Limits.SHORT_NOTICE_DAYS - 1)
    _give_notice(client, later, offset=Limits.SHORT_NOTICE_DAYS)

    rooms = _public_rooms(client)

    assert set(rooms) == {"100", "101"}
    assert rooms["100"]["available_from"] is None
    assert rooms["101"]["available_from"] == _day(Limits.SHORT_NOTICE_DAYS - 1)


def test_homepage_drops_a_room_once_the_notice_is_withdrawn(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    tenant, _ = _tenant(client, mongo_database, auth, "a@example.com", "101")
    _give_notice(client, tenant, offset=10)
    assert "101" in _public_rooms(client)

    client.delete(_url(Route.TENANT_MOVE_OUT), headers=tenant)

    assert "101" not in _public_rooms(client)


def test_homepage_ignores_the_old_tenants_notice_after_a_new_one_moves_in(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    """A terminated contract keeps its notice, but its room belongs to the new tenant."""
    tenant, contract_id = _tenant(client, mongo_database, auth, "a@example.com", "101")
    _give_notice(client, tenant, offset=10)
    client.patch(
        _url(Route.CONTRACT_DETAIL, contract_id=contract_id),
        json={"status": ContractStatus.TERMINATED},
        headers=auth,
    )
    assert _public_rooms(client)["101"]["available_from"] is None  # vacant again

    room_id = _public_rooms(client)["101"]["id"]
    create_contract(client, auth, room_id, tenant_email="new@example.com")

    assert "101" not in _public_rooms(client)
