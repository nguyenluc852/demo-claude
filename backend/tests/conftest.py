from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.common.security import hash_password
from app.core.config import settings
from app.core.constants import ApiPrefix, AuthScheme, Collection, Header, Route, UserRole

# Point the whole suite at its own database BEFORE app.main imports anything that
# resolves it. The tests wipe every collection they touch, which must never be
# the database a running dev server is serving from.
settings.mongodb_db = f"{settings.mongodb_db}_test"

# Same reasoning for outbound mail. Signing a contract sends a verification
# email, so a developer with a real mail credential in .env would have the suite
# mail strangers from their own account on every run. Clearing the key makes
# services/email.py log the message instead — the flows still run end to end.
settings.brevo_api_key = ""

from app.main import app  # noqa: E402  (import order is deliberate, see above)
from app.services import contract as contract_module  # noqa: E402
from app.services.item import item_service  # noqa: E402

API = f"{ApiPrefix.ROOT}{ApiPrefix.V1}"

EARLY_TODAY = date(2020, 1, 1)

ADMIN_EMAIL = "admin@motel.example.com"
# Fixture-only, on the throwaway test database. Deliberately not a password
# anyone would be tempted to reuse — the real seed operator comes from
# SEED_ADMIN_PASSWORD in the environment.
ADMIN_PASSWORD = "pytest-fixture-only"

_MANAGED_COLLECTIONS = (
    Collection.USERS,
    Collection.ROOMS,
    Collection.CONTRACTS,
    Collection.CONTRACT_INTAKES,
    Collection.METER_READINGS,
    Collection.INVOICES,
    Collection.LEADS,
    Collection.RESIDENTS,
    Collection.VEHICLES,
    Collection.BUILDINGS,
    Collection.SERVICES,
    Collection.MOVE_OUT_NOTICES,
)


@pytest.fixture
def mongo_database() -> Iterator[Any]:
    """Direct database access, for asserting on rows the API does not expose."""
    mongo: MongoClient[dict[str, Any]] = MongoClient(settings.mongodb_url)
    yield mongo[settings.mongodb_db]
    mongo.close()


@pytest.fixture(autouse=True)
def clean_database() -> Iterator[None]:
    """Empty every collection the tests write to, so cases stay independent.

    Services are wiped too: every price row belongs to a building, and the
    buildings are wiped, so a kept row would point at a building that is gone.
    The lifespan (entered by `client`, after this fixture) recreates the default
    building and seeds its price list, so each case starts with one of each.
    """
    mongo: MongoClient[dict[str, Any]] = MongoClient(settings.mongodb_url)
    database = mongo[settings.mongodb_db]
    for name in _MANAGED_COLLECTIONS:
        database[name].delete_many({})
    yield
    mongo.close()


@pytest.fixture(autouse=True)
def early_today(monkeypatch: pytest.MonkeyPatch) -> None:
    """Freeze "today" for the start-date rule at a day before every fixture date.

    The suite signs leases starting in 2026 that are already in the past, and
    they must keep signing as the calendar moves. Patched where the contract
    service looks the name up; `test_contract_start_date` moves it again.
    """
    monkeypatch.setattr(contract_module, "today_utc", lambda: EARLY_TODAY)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Fresh client with the item store reset, so tests stay independent."""
    item_service._items.clear()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def admin_token(client: TestClient, mongo_database: Any) -> str:
    mongo_database[Collection.USERS].insert_one(
        {
            "username": "admin",
            "email": ADMIN_EMAIL,
            "password_hash": hash_password(ADMIN_PASSWORD),
            "role": UserRole.ADMIN,
            "created_at": datetime.now(UTC),
            "email_verified": True,
        }
    )
    response = client.post(
        f"{API}{Route.AUTH_LOGIN}", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 200
    token: str = response.json()["data"]["access_token"]
    return token


@pytest.fixture
def auth(admin_token: str) -> dict[str, str]:
    return {Header.AUTHORIZATION: f"{AuthScheme.BEARER} {admin_token}"}
