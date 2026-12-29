import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo.errors import AutoReconnect

from app.common.exceptions import ConflictError, EmailDeliveryError
from app.common.security import hash_password
from app.core.config import settings
from app.core.constants import (
    AuthScheme,
    Collection,
    Field,
    Header,
    IntakeStatus,
    PaymentCycle,
    QueryParam,
    RoomStatus,
    Route,
    UserRole,
)
from app.core.messages import EmailTemplate, ErrorMessage, SuccessMessage
from app.services import contract_intake as intake_module
from app.services.contract import contract_service
from app.services.user import user_service
from tests.conftest import ADMIN_PASSWORD, API
from tests.factories import LONG_TERM_END, create_building, create_contract, create_room

INTAKES = f"{API}{Route.CONTRACT_INTAKES}"
PUBLIC = f"{API}{Route.PUBLIC_CONTRACT_INTAKE}"
RECIPIENT = "intake@example.com"
SUBMISSION = {
    "consent_accepted": True,
    "policy_version": "1.0",
    "tenant_name": "Nguyen Van A",
    "tenant_id_card": "001234567",
    "tenant_phone": "0912345678",
    "tenant_birth_date": "1996-05-03",
    "tenant_occupation": None,
    "tenant_address": "Da Nang",
    "tenant_id_card_date": "2021-01-01",
    "tenant_id_card_place": "Da Nang",
}
TERMS = {
    "start_date": "2026-01-01T00:00:00Z",
    "end_date": LONG_TERM_END,
    "deposit": 1_000_000,
    "payment_cycle": PaymentCycle.MONTHLY,
    "occupants": 2,
    "electric_vehicles": 1,
    "uses_laundry": True,
    "note": "Hợp đồng thử nghiệm",
}


def _path(route: str, intake_id: str) -> str:
    return f"{API}{route.format(intake_id=intake_id)}"


def _invite(
    client: TestClient, auth: dict[str, str], room_id: str, email: str = RECIPIENT
) -> dict[str, Any]:
    response = client.post(INTAKES, headers=auth, json={Field.ROOM_ID: room_id, Field.EMAIL: email})
    assert response.status_code == 201, response.text
    invitation: dict[str, Any] = response.json()["data"]
    return invitation


def _token(invitation: dict[str, Any]) -> str:
    link = urlsplit(invitation["link"])
    assert link.path == Route.CONTRACT_INTAKE_FORM
    assert not link.query
    return parse_qs(link.fragment)[QueryParam.TOKEN][0]


def _header(invitation: dict[str, Any]) -> dict[str, str]:
    return {Header.CONTRACT_INTAKE_TOKEN: _token(invitation)}


def _detail(client: TestClient, auth: dict[str, str], intake_id: str) -> dict[str, Any]:
    response = client.get(_path(Route.CONTRACT_INTAKE_DETAIL, intake_id), headers=auth)
    assert response.status_code == 200, response.text
    intake: dict[str, Any] = response.json()["data"]
    return intake


def _submitted(
    client: TestClient, auth: dict[str, str], room_id: str, email: str = RECIPIENT
) -> dict[str, Any]:
    invitation = _invite(client, auth, room_id, email)
    assert client.post(PUBLIC, headers=_header(invitation), json=SUBMISSION).status_code == 200
    return _detail(client, auth, invitation["intake"]["id"])


@pytest.mark.parametrize("role", [None, UserRole.MANAGER, UserRole.TENANT])
def test_intake_management_requires_staff_with_building_access(
    client: TestClient, auth: dict[str, str], mongo_database: Any, role: str | None
) -> None:
    room = create_room(client, auth)
    intake_id = _invite(client, auth, room["id"])["intake"]["id"]
    headers = {}
    expected = 401
    if role is not None:
        email = f"{role}@example.com"
        mongo_database[Collection.USERS].insert_one({
            Field.EMAIL: email,
            Field.USERNAME: role,
            Field.PASSWORD_HASH: hash_password(ADMIN_PASSWORD),
            Field.ROLE: role,
            Field.CREATED_AT: datetime.now(UTC),
            "email_verified": True,
        })
        login = client.post(
            f"{API}{Route.AUTH_LOGIN}", json={"email": email, "password": ADMIN_PASSWORD}
        )
        assert login.status_code == 200
        headers = {
            Header.AUTHORIZATION: f"{AuthScheme.BEARER} {login.json()['data']['access_token']}"
        }
        expected = 403
    listing = client.get(INTAKES, headers=headers)
    if role == UserRole.MANAGER:
        assert listing.status_code == 200 and listing.json()["data"] == []
        expected = 404
    else:
        assert listing.status_code == expected
    detail = _path(Route.CONTRACT_INTAKE_DETAIL, intake_id)
    assert client.get(detail, headers=headers).status_code == expected
    assert client.post(
        INTAKES, headers=headers, json={Field.ROOM_ID: room["id"], Field.EMAIL: RECIPIENT}
    ).status_code == expected
    for route, payload in (
        (Route.CONTRACT_INTAKE_APPROVE, TERMS),
        (Route.CONTRACT_INTAKE_REQUEST_REVISION, {Field.REASON: "Xin sửa thông tin"}),
        (Route.CONTRACT_INTAKE_REISSUE, {}),
        (Route.CONTRACT_INTAKE_CANCEL, {}),
    ):
        response = client.post(
            _path(route, intake_id), headers=headers, json={Field.REVISION: 0, **payload}
        )
        assert response.status_code == expected


def test_manager_can_run_intake_only_for_editable_buildings(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    room = create_room(client, auth)
    other_building = create_building(client, auth, "Tòa ngoài phạm vi")
    other_room = create_room(client, auth, building_id=other_building["id"])
    outside = _invite(client, auth, other_room["id"], "outside@example.com")["intake"]
    credentials = {"email": "intake-manager@example.com", "password": ADMIN_PASSWORD}
    response = client.post(
        f"{API}{Route.USERS}", headers=auth, json={**credentials, "username": "intake-manager"}
    )
    manager_id = response.json()["data"]["id"]
    mongo_database[Collection.USERS].update_one(
        {Field.ID: ObjectId(manager_id)},
        {"$set": {Field.BUILDING_ACCESS: [
            {"building_id": room["building_id"], "access": "edit"},
            {"building_id": other_building["id"], "access": "view"},
        ]}},
    )
    login = client.post(f"{API}{Route.AUTH_LOGIN}", json=credentials)
    headers = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {login.json()['data']['access_token']}"}

    assert client.post(
        INTAKES, headers=headers, json={Field.ROOM_ID: other_room["id"], Field.EMAIL: RECIPIENT}
    ).status_code == 403
    outside_url = _path(Route.CONTRACT_INTAKE_APPROVE, outside["id"])
    assert client.post(
        outside_url, headers=headers, json={**TERMS, Field.REVISION: outside["revision"]}
    ).status_code == 403

    own = _submitted(client, headers, room["id"])
    listed = client.get(INTAKES, headers=headers).json()
    assert listed["meta"]["total"] == 1
    assert [item["id"] for item in listed["data"]] == [own["id"]]
    revised = client.post(
        _path(Route.CONTRACT_INTAKE_REQUEST_REVISION, own["id"]), headers=headers,
        json={Field.REVISION: own["revision"], Field.REASON: "Sửa họ tên"},
    )
    assert revised.status_code == 200
    token = _header(revised.json()["data"])
    assert client.post(PUBLIC, headers=token, json=SUBMISSION).status_code == 200
    latest = _detail(client, headers, own["id"])
    approved = client.post(
        _path(Route.CONTRACT_INTAKE_APPROVE, own["id"]), headers=headers,
        json={**TERMS, Field.REVISION: latest["revision"]},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["building_id"] == room["building_id"]
    assert mongo_database[Collection.USERS].count_documents({Field.EMAIL: RECIPIENT}) == 1


def test_invitation_email_and_admin_page_expose_only_the_expected_fields(
    client: TestClient,
    auth: dict[str, str],
    mongo_database: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    sent: list[tuple[str, str, str, bool]] = []

    async def record(to: str, subject: str, html_body: str, *, sensitive: bool) -> None:
        sent.append((to, subject, html_body, sensitive))

    monkeypatch.setattr(settings, "brevo_api_key", "pytest-stub")
    monkeypatch.setattr(settings, "email_from", "stub@example.com")
    monkeypatch.setattr(intake_module, "send_email", record)
    room = create_room(client, auth)
    invitation = _invite(client, auth, room["id"], RECIPIENT.upper())
    intake = invitation["intake"]
    link = invitation["link"]
    token = _token(invitation)
    assert invitation["email_sent"] is True
    assert len(sent) == 1
    to, subject, html, sensitive = sent[0]
    assert (to, subject, sensitive) == (RECIPIENT, EmailTemplate.INTAKE_SUBJECT, True)
    assert link in html
    assert intake[Field.EMAIL] == RECIPIENT
    assert intake[Field.STATUS] == IntakeStatus.INVITED
    document = mongo_database[Collection.CONTRACT_INTAKES].find_one(
        {Field.ID: ObjectId(intake["id"])}
    )
    assert document[Field.TOKEN_DIGEST] != token
    assert token not in str(document)
    assert document[Field.EXPIRES_AT] - document[Field.CREATED_AT] == timedelta(days=7)
    assert token not in caplog.text and RECIPIENT not in caplog.text

    result = client.get(
        INTAKES, headers=auth,
        params={QueryParam.STATUS: IntakeStatus.INVITED, "page": 1, "size": 1},
    )
    assert result.status_code == 200
    assert result.headers[Header.CACHE_CONTROL] == Header.NO_STORE
    assert result.json() == {"data": [intake], "meta": {"page": 1, "size": 1, "total": 1}}
    assert _detail(client, auth, intake["id"]) == intake
    assert token not in result.text and Field.TOKEN_DIGEST not in result.text
    assert mongo_database[Collection.USERS].count_documents({Field.EMAIL: RECIPIENT}) == 0
    assert mongo_database[Collection.CONTRACTS].count_documents({}) == 0
    assert mongo_database[Collection.ROOMS].find_one(
        {Field.ID: ObjectId(room["id"])}
    )[Field.STATUS] == RoomStatus.AVAILABLE

    invalid_query = client.get(INTAKES, headers=auth, params={QueryParam.STATUS: "invalid"})
    assert invalid_query.status_code == 422
    missing = _path(Route.CONTRACT_INTAKE_DETAIL, "missing")
    assert client.get(missing, headers=auth).status_code == 404


def test_mail_failure_keeps_copy_link_valid(
    client: TestClient, auth: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def refuse(*_: Any, **__: Any) -> None:
        raise EmailDeliveryError

    monkeypatch.setattr(settings, "brevo_api_key", "pytest-stub")
    monkeypatch.setattr(settings, "email_from", "stub@example.com")
    monkeypatch.setattr(intake_module, "send_email", refuse)
    room = create_room(client, auth)
    invitation = _invite(client, auth, room["id"])
    assert invitation["email_sent"] is False
    assert client.get(PUBLIC, headers=_header(invitation)).status_code == 200


def test_expired_link_can_be_reissued_and_cancelled(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    room = create_room(client, auth)
    invitation = _invite(client, auth, room["id"])
    intake = invitation["intake"]
    collection = mongo_database[Collection.CONTRACT_INTAKES]
    collection.update_one(
        {Field.ID: ObjectId(intake["id"])},
        {"$set": {Field.EXPIRES_AT: datetime.now(UTC) - timedelta(seconds=1)}},
    )
    stale = _header(invitation)
    assert client.get(PUBLIC, headers=stale).status_code == 404
    assert client.post(PUBLIC, headers=stale, json=SUBMISSION).status_code == 404
    assert client.get(PUBLIC, params={QueryParam.TOKEN: _token(invitation)}).status_code == 404

    reissue = _path(Route.CONTRACT_INTAKE_REISSUE, intake["id"])
    payload = {Field.REVISION: intake[Field.REVISION]}
    fresh = client.post(reissue, headers=auth, json=payload).json()["data"]
    assert client.post(reissue, headers=auth, json=payload).status_code == 409
    assert client.get(PUBLIC, headers=stale).status_code == 404
    assert client.get(PUBLIC, headers=_header(fresh)).status_code == 200

    cancel = client.post(
        _path(Route.CONTRACT_INTAKE_CANCEL, intake["id"]), headers=auth,
        json={Field.REVISION: fresh["intake"][Field.REVISION]},
    )
    assert cancel.status_code == 200
    assert cancel.json()["data"][Field.STATUS] == IntakeStatus.CANCELLED
    assert client.post(PUBLIC, headers=_header(fresh), json=SUBMISSION).status_code == 404
    assert Field.TOKEN_DIGEST not in collection.find_one({Field.ID: ObjectId(intake["id"])})


def test_submit_once_and_request_revision_twice(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    room = create_room(client, auth)
    invitation = _invite(client, auth, room["id"])
    intake_id = invitation["intake"]["id"]
    headers = _header(invitation)
    for field in (Field.EMAIL, Field.ROOM_ID, Field.START_DATE, Field.TENANT_EMAIL):
        response = client.post(PUBLIC, headers=headers, json={**SUBMISSION, field: "injected"})
        assert response.status_code == 422

    opened = client.get(PUBLIC, headers=headers).json()["data"]
    assert opened["policy"]["version"] == "1.0"
    assert "An Cư Home" in opened["policy"]["consent_label"]
    assert client.post(
        PUBLIC, headers=headers, json={**SUBMISSION, "policy_version": "0.9"}
    ).status_code == 409
    for invalid_consent in (False, None, 1):
        assert client.post(
            PUBLIC, headers=headers, json={**SUBMISSION, "consent_accepted": invalid_consent}
        ).status_code == 422
    no_consent = {key: value for key, value in SUBMISSION.items() if key != "consent_accepted"}
    assert client.post(PUBLIC, headers=headers, json=no_consent).status_code == 422
    assert _detail(client, auth, intake_id)["consent_history"] == []

    barrier = Barrier(2, timeout=10)

    def submit() -> int:
        barrier.wait()
        return client.post(PUBLIC, headers=headers, json=SUBMISSION).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = [pool.submit(submit) for _ in range(2)]
        assert sorted(response.result() for response in responses) == [200, 404]

    latest = _detail(client, auth, intake_id)
    assert latest[Field.REVISION] == invitation["intake"][Field.REVISION] + 1
    assert latest[Field.STATUS] == IntakeStatus.SUBMITTED
    [consent] = latest["consent_history"]
    assert consent["policy"] == opened["policy"]
    assert consent["email"] == RECIPIENT and consent["tenant_name"] == SUBMISSION[Field.TENANT_NAME]
    assert consent["submission_revision"] == latest[Field.REVISION]
    assert consent["accepted_at"] == latest[Field.UPDATED_AT]
    assert "consent_accepted" not in latest[Field.SUBMISSION]
    for number in range(2):
        note = f"Vui lòng sửa thông tin lần {number + 1}"
        correction = client.post(
            _path(Route.CONTRACT_INTAKE_REQUEST_REVISION, intake_id), headers=auth,
            json={Field.REVISION: latest[Field.REVISION], Field.REASON: note},
        )
        assert correction.status_code == 200
        data = correction.json()["data"]
        assert data["intake"][Field.SUBMISSION] == latest[Field.SUBMISSION]
        assert client.get(PUBLIC, headers=headers).status_code == 404
        headers = _header(data)
        opened = client.get(PUBLIC, headers=headers)
        assert opened.status_code == 200
        public_data = opened.json()["data"]
        assert set(public_data) == {Field.ROOM_NUMBER, Field.REASON, Field.EXPIRES_AT, "policy"}
        assert public_data[Field.REASON] == note
        name = f"Nguyen Van {number + 2}"
        sent = client.post(PUBLIC, headers=headers, json={**SUBMISSION, Field.TENANT_NAME: name})
        assert sent.json() == {"data": {"message": SuccessMessage.INTAKE_SUBMITTED}}
        latest = _detail(client, auth, intake_id)
        assert latest[Field.SUBMISSION][Field.TENANT_NAME] == name
        assert latest[Field.REASON] == note
        assert len(latest["consent_history"]) == number + 2
        assert latest["consent_history"][0] == consent
        assert latest["consent_history"][-1]["tenant_name"] == name
        assert latest["consent_history"][-1]["submission_revision"] == latest[Field.REVISION]


    assert mongo_database[Collection.CONTRACTS].count_documents({}) == 0
    assert mongo_database[Collection.USERS].count_documents({Field.EMAIL: RECIPIENT}) == 0
    assert mongo_database[Collection.ROOMS].find_one(
        {Field.ID: ObjectId(room["id"])}
    )[Field.STATUS] == RoomStatus.AVAILABLE


def _approval_path(intake: dict[str, Any]) -> str:
    return _path(Route.CONTRACT_INTAKE_APPROVE, intake["id"])


def _approval_payload(intake: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    return {Field.REVISION: intake[Field.REVISION], **TERMS, **overrides}


def test_approve_only_the_latest_submission_and_replay_the_same_contract(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    room = create_room(client, auth)
    first = _submitted(client, auth, room["id"])
    correction = client.post(
        _path(Route.CONTRACT_INTAKE_REQUEST_REVISION, first["id"]), headers=auth,
        json={Field.REVISION: first[Field.REVISION], Field.REASON: "Sửa họ tên"},
    ).json()["data"]
    latest_name = "Nguyen Van Corrected"
    submitted = client.post(
        PUBLIC, headers=_header(correction), json={**SUBMISSION, Field.TENANT_NAME: latest_name}
    )
    assert submitted.status_code == 200
    approve = _approval_path(first)
    assert client.post(approve, headers=auth, json=_approval_payload(first)).status_code == 409
    latest = _detail(client, auth, first["id"])
    payload = _approval_payload(latest)
    assert client.post(
        approve, headers=auth, json={**payload, Field.TENANT_EMAIL: "injected@example.com"},
    ).status_code == 422
    for _ in range(2):
        response = client.post(approve, headers=auth, json=payload)
        assert response.status_code == 200, response.text
        contract = response.json()["data"]
        assert contract[Field.TENANT_NAME] == latest_name
        assert contract[Field.TENANT_EMAIL] == RECIPIENT
        assert contract[Field.OCCUPANTS] == TERMS[Field.OCCUPANTS]
        assert contract[Field.USES_LAUNDRY] is True

    approved = _detail(client, auth, first["id"])
    assert approved[Field.STATUS] == IntakeStatus.APPROVED
    assert approved[Field.CONTRACT_ID] == contract["id"]
    assert mongo_database[Collection.CONTRACTS].count_documents({}) == 1
    accounts = list(mongo_database[Collection.USERS].find({Field.EMAIL: RECIPIENT}))
    assert len(accounts) == 1 and accounts[0][Field.CONTRACT_ID] == contract["id"]
    assert accounts[0]["email_verified"] is False
    assert mongo_database[Collection.ROOMS].find_one(
        {Field.ID: ObjectId(room["id"])}
    )[Field.STATUS] == RoomStatus.OCCUPIED


@pytest.mark.parametrize("room_change", ["moved", "occupied", "past", "tenant-conflict"])
def test_correctable_business_rejection_reopens_approval(
    client: TestClient, auth: dict[str, str], mongo_database: Any,
    monkeypatch: pytest.MonkeyPatch, room_change: str
) -> None:
    room = create_room(client, auth)
    intake = _submitted(client, auth, room["id"])
    payload = _approval_payload(intake)

    if room_change == "moved":
        building = create_building(client, auth)
        moved = client.patch(
            f"{API}{Route.ROOM_DETAIL.format(room_id=room['id'])}",
            headers=auth, json={Field.BUILDING_ID: building["id"]},
        )
        assert moved.status_code == 200
        expected_status, message = 409, ErrorMessage.INTAKE_ROOM_MOVED
    elif room_change == "occupied":
        create_contract(client, auth, room["id"], tenant_email="existing@example.com")
        expected_status, message = 409, ErrorMessage.ROOM_ALREADY_OCCUPIED
    elif room_change == "tenant-conflict":
        async def reject_tenant(*_: Any, **__: Any) -> None:
            raise ConflictError(ErrorMessage.RECORD_CHANGED)

        monkeypatch.setattr(user_service, "provision_tenant", reject_tenant)
        expected_status, message = 409, ErrorMessage.RECORD_CHANGED
    else:
        payload[Field.START_DATE] = "2019-01-01"
        expected_status, message = 400, ErrorMessage.CONTRACT_START_IN_PAST

    approve = client.post(_approval_path(intake), headers=auth, json=payload)
    assert approve.status_code == expected_status, approve.text
    assert approve.json()["error"]["message"] == message
    after = _detail(client, auth, intake["id"])
    assert after[Field.STATUS] == IntakeStatus.SUBMITTED
    assert after[Field.CONTRACT_ID] is None
    assert after[Field.REVISION] > intake[Field.REVISION]
    assert mongo_database[Collection.USERS].count_documents({Field.EMAIL: RECIPIENT}) == 0
    assert mongo_database[Collection.CONTRACTS].count_documents({}) == (
        1 if room_change == "occupied" else 0
    )
    if room_change in ("past", "tenant-conflict"):
        assert mongo_database[Collection.ROOMS].find_one(
            {Field.ID: ObjectId(room["id"])}
        )[Field.STATUS] == RoomStatus.AVAILABLE
    if room_change == "past":
        assert client.post(
            _approval_path(after), headers=auth, json=_approval_payload(after)
        ).status_code == 200


@pytest.mark.parametrize("account_committed", [False, True])
def test_approval_retry_reconciles_writes_without_provisioning_twice(
    client: TestClient,
    auth: dict[str, str],
    mongo_database: Any,
    monkeypatch: pytest.MonkeyPatch,
    account_committed: bool,
) -> None:
    room = create_room(client, auth)
    intake = _submitted(client, auth, room["id"])
    path, payload = _approval_path(intake), _approval_payload(intake)
    provision = user_service.provision_tenant
    provisions = 0

    async def interrupt(*args: Any, **kwargs: Any) -> None:
        nonlocal provisions
        provisions += 1
        if account_committed:
            await provision(*args, **kwargs)
        raise AutoReconnect("simulated interrupted write")

    monkeypatch.setattr(user_service, "provision_tenant", interrupt)
    initial = client.post(path, headers=auth, json=payload)
    assert initial.status_code == 409
    pending = _detail(client, auth, intake["id"])
    assert pending[Field.STATUS] == IntakeStatus.APPROVING
    contract_id = pending[Field.CONTRACT_ID]
    contracts = mongo_database[Collection.CONTRACTS]
    reserved = contracts.find_one({Field.ID: ObjectId(contract_id)})
    assert reserved is not None
    assert reserved[Field.CONTRACT_CREATION_PENDING]

    for retry_payload in (payload, _approval_payload(pending)):
        retry = client.post(path, headers=auth, json=retry_payload)
        if account_committed:
            assert retry.status_code == 200
            assert retry.json()["data"]["id"] == contract_id
        else:
            assert retry.status_code == 409
            assert retry.json()["error"]["message"] == ErrorMessage.INTAKE_APPROVAL_PENDING

    reconciled = _detail(client, auth, intake["id"])
    assert reconciled[Field.STATUS] == (
        IntakeStatus.APPROVED if account_committed else IntakeStatus.APPROVING
    )
    stored_contract = contracts.find_one({Field.ID: ObjectId(contract_id)})
    assert (Field.CONTRACT_CREATION_PENDING in stored_contract) is not account_committed
    assert contracts.count_documents({}) == 1
    assert mongo_database[Collection.USERS].count_documents(
        {Field.CONTRACT_ID: contract_id}
    ) == int(account_committed)
    assert provisions == 1


def test_retry_after_contract_service_finishes_reuses_contract(
    client: TestClient, auth: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    room = create_room(client, auth)
    intake = _submitted(client, auth, room["id"])
    path, payload = _approval_path(intake), _approval_payload(intake)

    async def lose_response(*_: Any) -> None:
        raise AutoReconnect("simulated error before final intake write")

    with monkeypatch.context() as patch:
        patch.setattr(intake_module.contract_intake_service, "_finish", lose_response)
        assert client.post(path, headers=auth, json=payload).status_code == 409
        pending = _detail(client, auth, intake["id"])
        assert pending[Field.STATUS] == IntakeStatus.APPROVING
        reserved = pending[Field.CONTRACT_ID]

    retry = client.post(path, headers=auth, json=payload)
    assert retry.status_code == 200
    assert retry.json()["data"]["id"] == reserved


@pytest.mark.parametrize("same_intake", [True, False])
def test_concurrent_approval_never_creates_two_leases(
    client: TestClient, auth: dict[str, str], mongo_database: Any,
    monkeypatch: pytest.MonkeyPatch, same_intake: bool,
) -> None:
    room = create_room(client, auth)
    first = _submitted(client, auth, room["id"])
    second = first if same_intake else _submitted(client, auth, room["id"], "other@example.com")
    if not same_intake:
        # Force both requests to pass the pre-insert occupancy read.
        active_for_room = contract_service.active_for_room
        occupancy_read = asyncio.Barrier(2)

        async def simultaneous_read(room_id: str) -> dict[str, Any] | None:
            existing = await active_for_room(room_id)
            await asyncio.wait_for(occupancy_read.wait(), timeout=10)
            return existing

        monkeypatch.setattr(contract_service, "active_for_room", simultaneous_read)

    barrier = Barrier(2, timeout=10)

    def approve(intake: dict[str, Any]) -> int:
        barrier.wait()
        return client.post(
            _approval_path(intake), headers=auth, json=_approval_payload(intake)
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(approve, intake) for intake in (first, second)]
        codes = sorted(result.result() for result in results)
    assert codes == [200, 409] or (same_intake and codes == [200, 200])
    assert mongo_database[Collection.CONTRACTS].count_documents({}) == 1
    assert mongo_database[Collection.USERS].count_documents({Field.ROLE: UserRole.TENANT}) == 1
