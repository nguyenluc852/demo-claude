"""Single Motor client for the process, plus the index set the queries rely on.

`connect()` / `close()` are driven by the FastAPI lifespan in main.py. Services
reach collections through `get_collection()` so no module holds a stale handle
across a reconnect.
"""

from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection, AsyncIOMotorDatabase

from app.core.config import settings
from app.core.constants import Collection, ContractStatus, Field

_client: AsyncIOMotorClient[dict[str, Any]] | None = None


async def connect() -> None:
    """Open the client and make sure every index the app queries by exists."""
    global _client
    if _client is not None:
        return
    _client = AsyncIOMotorClient(settings.mongodb_url)
    await _ensure_indexes(_client[settings.mongodb_db])


async def close() -> None:
    global _client
    if _client is None:
        return
    _client.close()
    _client = None


def get_database() -> AsyncIOMotorDatabase[dict[str, Any]]:
    if _client is None:
        raise RuntimeError("Mongo client is not connected")
    return _client[settings.mongodb_db]


def get_collection(name: str) -> AsyncIOMotorCollection[dict[str, Any]]:
    return get_database()[name]


async def _drop_index_if_present(
    db: AsyncIOMotorDatabase[dict[str, Any]], collection: str, field: str
) -> None:
    """Drop the ascending single-field index on `field`, if it still exists."""
    name = f"{field}_1"
    if name in await db[collection].index_information():
        await db[collection].drop_index(name)


async def _ensure_indexes(db: AsyncIOMotorDatabase[dict[str, Any]]) -> None:
    await db[Collection.USERS].create_index(Field.EMAIL, unique=True)
    await db[Collection.USERS].create_index(Field.USERNAME, unique=True)
    await db[Collection.USERS].create_index(Field.VERIFICATION_TOKEN, sparse=True)

    # Room numbers and service codes are unique per building, no longer
    # globally. The old single-field unique indexes would refuse a second "101"
    # in another building, so they go before the compound ones are built.
    await _drop_index_if_present(db, Collection.ROOMS, Field.ROOM_NUMBER)
    await _drop_index_if_present(db, Collection.SERVICES, Field.CODE)

    await db[Collection.ROOMS].create_index(
        [(Field.BUILDING_ID, 1), (Field.ROOM_NUMBER, 1)], unique=True
    )
    await db[Collection.ROOMS].create_index(Field.STATUS)

    await db[Collection.CONTRACTS].create_index(Field.ROOM_ID)
    await db[Collection.CONTRACTS].create_index(Field.STATUS)
    await db[Collection.CONTRACTS].create_index(Field.EMAIL)
    await db[Collection.CONTRACTS].create_index(Field.BUILDING_ID)
    await db[Collection.CONTRACTS].create_index(
        Field.ROOM_ID,
        name=ContractStatus.LIVE_ROOM_INDEX,
        unique=True,
        partialFilterExpression={Field.STATUS: {"$in": ContractStatus.LIVE}},
    )

    await db[Collection.CONTRACT_INTAKES].create_index(
        Field.TOKEN_DIGEST, unique=True, sparse=True
    )
    await db[Collection.CONTRACT_INTAKES].create_index(
        [(Field.STATUS, 1), (Field.UPDATED_AT, -1), (Field.ID, -1)]
    )
    await db[Collection.CONTRACT_INTAKES].create_index(
        [(Field.UPDATED_AT, -1), (Field.ID, -1)]
    )

    await db[Collection.METER_READINGS].create_index(
        [(Field.ROOM_ID, 1), (Field.PERIOD, 1)], unique=True
    )

    await db[Collection.INVOICES].create_index(
        [(Field.ROOM_ID, 1), (Field.PERIOD, 1)], unique=True
    )
    await db[Collection.INVOICES].create_index(Field.STATUS)
    await db[Collection.INVOICES].create_index(Field.CONTRACT_ID)
    await db[Collection.INVOICES].create_index(Field.BUILDING_ID)

    await db[Collection.RESIDENTS].create_index(Field.CONTRACT_ID)
    await db[Collection.VEHICLES].create_index(Field.CONTRACT_ID)
    await db[Collection.VEHICLES].create_index(Field.PLATE, unique=True)

    await db[Collection.SERVICES].create_index(
        [(Field.BUILDING_ID, 1), (Field.CODE, 1)], unique=True
    )

    await db[Collection.LEADS].create_index(Field.CREATED_AT)

    # One live notice per contract: the unique index is what stops two
    # concurrent submits from leaving a second one behind.
    await db[Collection.MOVE_OUT_NOTICES].create_index(Field.CONTRACT_ID, unique=True)
    await db[Collection.MOVE_OUT_NOTICES].create_index(Field.BUILDING_ID)
