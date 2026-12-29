"""A new lease cannot start before today; an existing one is never re-checked.

`conftest` freezes "today" at 2020-01-01 so the rest of the suite can keep its
2026 start dates. These cases move it to a fixed day of their own, so what they
assert does not depend on the day the suite runs.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.common.exceptions import BadRequestError
from app.core.config import settings
from app.core.constants import Collection, Field, PaymentCycle, RoomStatus, Route
from app.core.messages import ErrorMessage
from app.db import mongo
from app.schemas.contract import ContractCreate
from app.services import contract as contract_module
from app.services.contract import contract_service
from tests.conftest import API
from tests.factories import create_contract, create_room

TODAY = date(2027, 3, 10)
TEST_DB_SUFFIX = "_test"


def _at_midnight(day: date) -> str:
    return f"{day.isoformat()}T00:00:00Z"


@pytest.fixture
def frozen_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(contract_module, "today_utc", lambda: TODAY)


def _room_status(client: TestClient, auth: dict[str, str], room_id: str) -> str:
    response = client.get(f"{API}{Route.ROOM_DETAIL.format(room_id=room_id)}", headers=auth)
    status: str = response.json()["data"]["status"]
    return status


def test_start_date_yesterday_is_rejected(
    client: TestClient, auth: dict[str, str], frozen_today: None
) -> None:
    room = create_room(client, auth)
    response = client.post(
        f"{API}{Route.CONTRACTS}",
        json={
            "room_id": room["id"],
            "tenant_name": "Nguyen Van A",
            "tenant_id_card": "001234567",
            "tenant_phone": "0912345678",
            "tenant_email": "tenant@example.com",
            "start_date": _at_midnight(TODAY - timedelta(days=1)),
            "end_date": _at_midnight(TODAY + timedelta(days=365)),
            "deposit": 3_000_000,
            "payment_cycle": PaymentCycle.MONTHLY,
            "occupants": 2,
        },
        headers=auth,
    )

    assert response.status_code == 400
    assert response.json()["error"]["message"] == ErrorMessage.CONTRACT_START_IN_PAST
    assert _room_status(client, auth, room["id"]) == RoomStatus.AVAILABLE


def test_start_date_today_is_accepted(
    client: TestClient, auth: dict[str, str], frozen_today: None
) -> None:
    room = create_room(client, auth)
    contract = create_contract(
        client,
        auth,
        room["id"],
        start_date=_at_midnight(TODAY),
        end_date=_at_midnight(TODAY + timedelta(days=365)),
    )
    assert contract["start_date"].startswith(TODAY.isoformat())
    assert _room_status(client, auth, room["id"]) == RoomStatus.OCCUPIED


def test_unknown_room_is_still_404_before_the_date_check(
    client: TestClient, auth: dict[str, str], frozen_today: None
) -> None:
    response = client.post(
        f"{API}{Route.CONTRACTS}",
        json={
            "room_id": "0" * 24,
            "tenant_name": "Nguyen Van A",
            "tenant_id_card": "001234567",
            "tenant_phone": "0912345678",
            "tenant_email": "tenant@example.com",
            "start_date": _at_midnight(TODAY - timedelta(days=1)),
            "end_date": _at_midnight(TODAY + timedelta(days=365)),
            "deposit": 3_000_000,
            "payment_cycle": PaymentCycle.MONTHLY,
            "occupants": 2,
        },
        headers=auth,
    )
    assert response.status_code == 404


def test_editing_a_running_contract_ignores_the_start_date(
    client: TestClient,
    auth: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    frozen_today: None,
) -> None:
    room = create_room(client, auth)
    contract = create_contract(
        client,
        auth,
        room["id"],
        start_date=_at_midnight(TODAY),
        end_date=_at_midnight(TODAY + timedelta(days=365)),
    )

    # Sixty days on, the start date lies in the past; a phone change must still go through.
    monkeypatch.setattr(contract_module, "today_utc", lambda: TODAY + timedelta(days=60))
    response = client.patch(
        f"{API}{Route.CONTRACT_DETAIL.format(contract_id=contract['id'])}",
        json={"tenant_phone": "0987654321"},
        headers=auth,
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["tenant_phone"] == "0987654321"


@pytest.fixture
async def connected() -> Any:
    """The seed calls the service directly, so the case opens the connection it opens."""
    assert settings.mongodb_db.endswith(TEST_DB_SUFFIX), settings.mongodb_db
    await mongo.connect()
    yield
    await mongo.close()


def _backdated_payload(room_id: str) -> ContractCreate:
    start = datetime.combine(TODAY, datetime.min.time(), tzinfo=UTC) - timedelta(days=120)
    return ContractCreate(
        room_id=room_id,
        tenant_name="Nguyen Van A",
        tenant_id_card="001234567",
        tenant_phone="0912345678",
        tenant_email="tenant@example.com",
        start_date=start,
        end_date=start + timedelta(days=365),
        deposit=3_000_000,
        payment_cycle=PaymentCycle.MONTHLY,
        occupants=2,
    )


def _insert_room(mongo_database: Any) -> str:
    building = mongo_database[Collection.BUILDINGS].insert_one(
        {Field.NAME: "Tòa A", Field.CREATED_AT: datetime.now(UTC)}
    )
    result = mongo_database[Collection.ROOMS].insert_one(
        {
            Field.BUILDING_ID: str(building.inserted_id),
            Field.ROOM_NUMBER: "101",
            Field.STATUS: RoomStatus.AVAILABLE,
        }
    )
    return str(result.inserted_id)


async def test_backdated_create_without_the_flag_is_rejected(
    mongo_database: Any, connected: None, frozen_today: None
) -> None:
    room_id = _insert_room(mongo_database)
    with pytest.raises(BadRequestError) as raised:
        await contract_service.create(_backdated_payload(room_id))
    assert raised.value.message == ErrorMessage.CONTRACT_START_IN_PAST
    assert mongo_database[Collection.CONTRACTS].count_documents({}) == 0


async def test_seed_style_backdated_create_is_allowed(
    mongo_database: Any, connected: None, frozen_today: None
) -> None:
    room_id = _insert_room(mongo_database)
    contract = await contract_service.create(
        _backdated_payload(room_id), allow_past_start=True
    )
    assert contract.room_id == room_id
    assert mongo_database[Collection.CONTRACTS].count_documents({}) == 1
