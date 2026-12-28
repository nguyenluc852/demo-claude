from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient

from app.common.security import hash_password, verify_password
from app.core.config import settings
from app.core.constants import AuthScheme, Collection, Field, Header, Route, UserRole
from app.core.messages import ErrorCode, SuccessMessage
from app.db import mongo
from scripts.set_admin_password import set_admin_password
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, API


def test_admin_creates_manager(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    url = f"{API}{Route.USERS}"
    payload = {"username": "manager1", "email": "manager1@example.com", "password": ADMIN_PASSWORD}
    assert client.post(f"{API}/auth/register", json=payload).status_code == 404
    assert client.post(url, json=payload).status_code == 401
    invalid_fields: list[dict[str, object]] = [{"role": UserRole.ADMIN}, {"building_access": []}]
    for extra in invalid_fields:
        assert client.post(url, headers=auth, json={**payload, **extra}).status_code == 422
    response = client.post(url, headers=auth, json=payload)
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["role"] == UserRole.MANAGER and data["building_access"] == []
    assert {"access_token", "password", "password_hash"}.isdisjoint(data)
    assert (
        client.get(f"{API}{Route.AUTH_ME}", headers=auth).json()["data"]["role"] == UserRole.ADMIN
    )
    for change in ({"username": "other"}, {"email": "other@example.com"}):
        assert client.post(url, headers=auth, json={**payload, **change}).status_code == 409
    login = client.post(
        f"{API}{Route.AUTH_LOGIN}", json={"email": payload["email"], "password": ADMIN_PASSWORD}
    )
    headers = {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {login.json()['data']['access_token']}"}
    for role in (UserRole.MANAGER, UserRole.TENANT):
        detail = Route.USER_DETAIL.format(user_id=data["id"])
        assert client.patch(f"{API}{detail}", headers=auth, json={"role": role}).status_code == 200
        assert (
            client.post(
                url,
                headers=headers,
                json={**payload, "username": "other", "email": "other@example.com"},
            ).status_code
            == 403
        )
    assert mongo_database[Collection.USERS].count_documents({}) == 2


def test_login_rejects_wrong_password(client: TestClient, admin_token: str) -> None:
    response = client.post(
        f"{API}{Route.AUTH_LOGIN}", json={"email": ADMIN_EMAIL, "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == ErrorCode.UNAUTHORIZED


def test_me_returns_the_caller(client: TestClient, auth: dict[str, str]) -> None:
    response = client.get(f"{API}{Route.AUTH_ME}", headers=auth)
    assert response.status_code == 200
    assert response.json()["data"]["email"] == ADMIN_EMAIL


def test_cms_requires_a_token(client: TestClient) -> None:
    assert client.get(f"{API}{Route.ROOMS}").status_code == 401


def test_login_succeeds_for_seeded_admin(client: TestClient, admin_token: str) -> None:
    response = client.post(
        f"{API}{Route.AUTH_LOGIN}", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 200


PASSWORD_CHANGE = f"{API}{Route.AUTH_CHANGE_PASSWORD}"
LOGIN = f"{API}{Route.AUTH_LOGIN}"
ME = f"{API}{Route.AUTH_ME}"
NEW_PASSWORD = "new-pytest-fixture-only"


def _change_payload(**overrides: str) -> dict[str, str]:
    return {
        "current_password": ADMIN_PASSWORD,
        "new_password": NEW_PASSWORD,
        "confirm_password": NEW_PASSWORD,
        **overrides,
    }


def _token_headers(token: str) -> dict[str, str]:
    return {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {token}"}


def _legacy_headers(user_id: Any, **claims: Any) -> dict[str, str]:
    token = jwt.encode(
        {
            AuthScheme.SUBJECT_CLAIM: str(user_id),
            AuthScheme.EXPIRY_CLAIM: datetime.now(UTC) + timedelta(minutes=5),
            **claims,
        },
        settings.jwt_secret,
        algorithm=AuthScheme.JWT_ALGORITHM,
    )
    return _token_headers(token)


@pytest.mark.parametrize("role", UserRole.ALL)
def test_change_password_revokes_all_existing_sessions(
    client: TestClient, mongo_database: Any, role: str
) -> None:
    users = mongo_database[Collection.USERS]
    user_id = users.insert_one({
        Field.USERNAME: "password-test",
        Field.EMAIL: ADMIN_EMAIL,
        Field.PASSWORD_HASH: hash_password(ADMIN_PASSWORD),
        Field.ROLE: role,
        Field.CREATED_AT: datetime.now(UTC),
        "email_verified": True,
    }).inserted_id
    legacy = _legacy_headers(user_id)
    credentials = {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    login = client.post(LOGIN, json=credentials)
    assert login.status_code == 200
    session = _token_headers(login.json()["data"]["access_token"])
    for headers in (legacy, session):
        assert client.get(ME, headers=headers).status_code == 200

    changed = client.post(PASSWORD_CHANGE, headers=legacy, json=_change_payload())
    assert changed.status_code == 200
    assert changed.json() == {"data": {"message": SuccessMessage.PASSWORD_CHANGED}}
    assert users.find_one({Field.ID: user_id})[Field.AUTH_VERSION] == 1
    for headers in (legacy, session):
        assert client.get(ME, headers=headers).status_code == 401
    assert client.post(LOGIN, json=credentials).status_code == 401

    fresh = client.post(LOGIN, json={**credentials, "password": NEW_PASSWORD})
    assert fresh.status_code == 200
    result = client.get(ME, headers=_token_headers(fresh.json()["data"]["access_token"]))
    assert result.status_code == 200
    assert Field.AUTH_VERSION not in result.json()["data"]


@pytest.mark.parametrize("claim", [True, "0", 0.0, None, -1])
def test_current_user_rejects_malformed_session_version(
    client: TestClient, auth: dict[str, str], mongo_database: Any, claim: object
) -> None:
    user = mongo_database[Collection.USERS].find_one({Field.EMAIL: ADMIN_EMAIL})
    headers = _legacy_headers(user[Field.ID], **{AuthScheme.VERSION_CLAIM: claim})
    assert client.get(ME, headers=headers).status_code == 401


def test_invalid_password_changes_preserve_hash_and_session(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    users = mongo_database[Collection.USERS]
    query = {Field.EMAIL: ADMIN_EMAIL}
    before = users.find_one(query)
    cases = (
        (400, _change_payload(current_password="wrong-pytest-fixture")),
        (400, _change_payload(new_password=ADMIN_PASSWORD, confirm_password=ADMIN_PASSWORD)),
        (422, _change_payload(confirm_password="different-pytest-fixture")),
        (422, _change_payload(new_password="ấ" * 25, confirm_password="ấ" * 25)),
    )
    for status, payload in cases:
        assert client.post(PASSWORD_CHANGE, headers=auth, json=payload).status_code == status
        assert users.find_one(query) == before
        assert client.get(ME, headers=auth).status_code == 200
    assert client.post(PASSWORD_CHANGE, json=_change_payload()).status_code == 401

    maximum = "ấ" * 24
    boundary = _change_payload(new_password=maximum, confirm_password=maximum)
    assert client.post(PASSWORD_CHANGE, headers=auth, json=boundary).status_code == 200


def test_concurrent_password_changes_only_increment_once(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    barrier = Barrier(2, timeout=10)

    def change() -> int:
        barrier.wait()
        return client.post(PASSWORD_CHANGE, headers=auth, json=_change_payload()).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = [pool.submit(change) for _ in range(2)]
        codes = sorted(response.result() for response in responses)
    assert codes[0] == 200 and codes[1] in (401, 409)

    document = mongo_database[Collection.USERS].find_one({Field.EMAIL: ADMIN_EMAIL})
    assert document[Field.AUTH_VERSION] == 1
    assert verify_password(NEW_PASSWORD, document[Field.PASSWORD_HASH])


def test_admin_password_script_revokes_old_jwts_and_redacts_password(
    client: TestClient,
    auth: dict[str, str],
    mongo_database: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    users = mongo_database[Collection.USERS]
    query = {Field.EMAIL: ADMIN_EMAIL}
    original = users.find_one(query)
    legacy = _legacy_headers(original[Field.ID])
    assert client.get(ME, headers=legacy).status_code == 200
    assert settings.mongodb_db.endswith("_test")
    monkeypatch.setattr(settings, "seed_admin_email", ADMIN_EMAIL)

    async def already_connected() -> None:
        pass

    async def reject_invalid_password() -> None:
        with pytest.raises(SystemExit, match="UTF-8 bytes"):
            await set_admin_password()

    with monkeypatch.context() as script:
        script.setattr(mongo, "connect", already_connected)
        script.setattr(mongo, "close", already_connected)
        script.setattr(settings, "seed_admin_password", "ấ" * 25)
        assert client.portal is not None
        client.portal.call(reject_invalid_password)
        assert users.find_one(query) == original
        script.setattr(settings, "seed_admin_password", NEW_PASSWORD)
        client.portal.call(set_admin_password)

    updated = users.find_one(query)
    output = capsys.readouterr()
    assert updated[Field.AUTH_VERSION] == 1
    assert NEW_PASSWORD not in output.out + output.err
    assert updated[Field.PASSWORD_HASH] not in output.out + output.err
    assert client.get(ME, headers=legacy).status_code == 401
    assert client.get(ME, headers=auth).status_code == 401
    login = client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": NEW_PASSWORD})
    assert login.status_code == 200
