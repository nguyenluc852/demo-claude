from typing import Any

from fastapi.testclient import TestClient

from app.core.constants import AuthScheme, Collection, Header, Route, UserRole
from app.core.messages import ErrorCode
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
