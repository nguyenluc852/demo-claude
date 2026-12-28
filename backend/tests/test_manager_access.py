from typing import Any

from bson import ObjectId
from fastapi.testclient import TestClient

from app.core.constants import AuthScheme, Header, Route, UserRole
from tests.conftest import ADMIN_PASSWORD, API
from tests.factories import create_building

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
