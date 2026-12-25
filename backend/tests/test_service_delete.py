"""A price row that is in use cannot be deleted; it has to be paused first.

Deleting a building is the exception: its whole price list goes with it, active
rows included, because no screen could show rows of a building that is gone.
"""

from typing import Any

from bson import ObjectId
from fastapi.testclient import TestClient

from app.core.constants import Collection, Field, Route
from app.core.messages import ErrorCode, ErrorMessage
from tests.conftest import API
from tests.factories import building_services, create_building, default_building_id


def _detail(service_id: str) -> str:
    return f"{API}{Route.SERVICE_DETAIL.format(service_id=service_id)}"


def _first_active(client: TestClient, auth: dict[str, str]) -> dict[str, Any]:
    services = building_services(client, auth, default_building_id(client, auth))
    return next(s for s in services if s[Field.ACTIVE])


def _listed_ids(client: TestClient, auth: dict[str, str]) -> set[str]:
    services = building_services(client, auth, default_building_id(client, auth))
    return {s["id"] for s in services}


def test_active_service_cannot_be_deleted(client: TestClient, auth: dict[str, str]) -> None:
    service = _first_active(client, auth)

    response = client.delete(_detail(service["id"]), headers=auth)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == ErrorCode.CONFLICT
    assert response.json()["error"]["message"] == ErrorMessage.SERVICE_ACTIVE_CANNOT_DELETE
    assert service["id"] in _listed_ids(client, auth)


def test_inactive_service_can_be_deleted(client: TestClient, auth: dict[str, str]) -> None:
    service = _first_active(client, auth)
    paused = client.patch(_detail(service["id"]), json={Field.ACTIVE: False}, headers=auth)
    assert paused.status_code == 200, paused.text

    assert client.delete(_detail(service["id"]), headers=auth).status_code == 204
    assert service["id"] not in _listed_ids(client, auth)


def test_unknown_service_is_404(client: TestClient, auth: dict[str, str]) -> None:
    response = client.delete(_detail(str(ObjectId())), headers=auth)
    assert response.status_code == 404
    assert response.json()["error"]["message"] == ErrorMessage.SERVICE_NOT_FOUND


def test_deleting_a_building_removes_its_active_prices(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    building = create_building(client, auth, name="Toa B")
    scope = {Field.BUILDING_ID: building["id"]}
    # A new building is backfilled with the default list, every row switched on.
    assert mongo_database[Collection.SERVICES].count_documents({**scope, Field.ACTIVE: True}) > 0

    response = client.delete(
        f"{API}{Route.BUILDING_DETAIL.format(building_id=building['id'])}", headers=auth
    )

    assert response.status_code == 204
    assert mongo_database[Collection.SERVICES].count_documents(scope) == 0
