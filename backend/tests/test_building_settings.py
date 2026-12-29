from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.common.docx_fill import DocxTemplate, FieldFill
from app.core.config import settings
from app.core.constants import BuildingTemplateId, Business, Collection, DocxField, Field, Route
from app.schemas.building import BuildingSettings
from tests.conftest import API
from tests.docx_helpers import entries, paragraph_with, template_bytes
from tests.factories import create_building, create_contract, create_room
from tests.test_contract_intake import TERMS, _path, _submitted
from tests.test_manager_access import manager


def settings_path(building_id: str) -> str:
    return f"{API}{Route.BUILDING_SETTINGS.format(building_id=building_id)}"


def configured_settings(template: str = BuildingTemplateId.AN_CU_HOME) -> dict[str, Any]:
    return {
        "manager_id": None,
        "contact_phone": "0901000200",
        "zalo_phone": "0901000300",
        "contract_template_id": template,
        "party_a": {
            "name": "Party A Fixture",
            "address": "42 Fixture Street",
            "id_number": "000000123",
        },
        "payment": {
            "bank_name": "Fixture Bank",
            "bank_bin": "970436",
            "account_number": "000001234",
            "account_holder": "FIXTURE ACCOUNT HOLDER",
        },
    }


def test_building_settings_isolation_and_manager_validation(
    client: TestClient, auth: dict[str, str], mongo_database: Any
) -> None:
    first = create_building(client, auth, "Settings A")["id"]
    second = create_building(client, auth, "Settings B")["id"]
    a, b = settings_path(first), settings_path(second)
    defaults = BuildingSettings().model_dump()
    assert client.get(a, headers=auth).json()["data"] == defaults
    assert client.get(b, headers=auth).json()["data"] == defaults

    user_url, manager_auth = manager(client, auth)
    manager_id = user_url.rsplit("/", 1)[-1]
    payload = configured_settings()
    for url, headers, expected in ((a, manager_auth, 403), (a, {}, 401)):
        assert client.get(url, headers=headers).status_code == expected
        assert client.put(url, headers=headers, json=payload).status_code == expected
    assert client.get(settings_path(str(ObjectId())), headers=auth).status_code == 404
    assert client.put(settings_path(str(ObjectId())), headers=auth, json=payload).status_code == 404
    assert (
        client.put(a, headers=auth, json={**payload, "manager_id": manager_id}).status_code == 400
    )

    grants = [{Field.BUILDING_ID: first, "access": "edit"}]
    assert (
        client.patch(user_url, headers=auth, json={Field.BUILDING_ACCESS: grants}).status_code
        == 200
    )
    for invalid in (
        {"party_a": {"name": "  ", "address": "Fixture"}},
        {"payment": {"bank_bin": "970436"}},
        {"payment": {**payload["payment"], "bank_bin": "123456"}},
        {"payment": {**payload["payment"], "account_number": "123<script>"}},
        {"contract_template_id": "custom"},
    ):
        response = client.put(a, headers=auth, json={**payload, **invalid})
        assert response.status_code == 422, response.text
    assert client.get(a, headers=auth).json()["data"] == defaults

    payload["manager_id"] = manager_id.upper()
    assert client.put(b, headers=auth, json=payload).status_code == 400
    response = client.put(a, headers=auth, json=payload)
    assert response.status_code == 200, response.text
    payload["manager_id"] = manager_id
    assert response.json()["data"] == payload
    assert client.put(a, headers=auth, json={}).status_code == 422
    assert client.put(a, headers=auth, json={"payment": None}).status_code == 422
    assert client.get(a, headers=auth).json()["data"] == payload
    assert client.get(b, headers=auth).json()["data"] == defaults
    public_room = create_room(client, auth, building_id=first)
    other_room = create_room(client, auth, building_id=second)
    listed = client.get(f"{API}{Route.PUBLIC_ROOMS}").json()["data"]
    rooms = {item["id"]: item for item in listed}
    assert rooms[public_room["id"]]["contact_phone"] == payload["contact_phone"]
    assert rooms[public_room["id"]]["zalo_phone"] == payload["zalo_phone"]
    assert rooms[other_room["id"]]["contact_phone"] is None
    assert {"manager_id", "payment", "party_a"}.isdisjoint(rooms[public_room["id"]])
    assert client.get(a, headers=manager_auth).status_code == 403
    assert (
        client.get(f"{API}{Route.AUTH_ME}", headers=manager_auth).json()["data"][
            Field.BUILDING_ACCESS
        ]
        == grants
    )

    # A saved contact designation cannot give access or survive losing the underlying grant.
    assert client.patch(user_url, headers=auth, json={Field.BUILDING_ACCESS: []}).status_code == 200
    assert client.get(a, headers=auth).json()["data"]["manager_id"] is None
    payload["manager_id"] = None
    assert client.put(a, headers=auth, json=payload).json()["data"] == payload


@pytest.mark.parametrize(
    ("template", "through_link"),
    [(BuildingTemplateId.ROOM_RENTAL, False), (BuildingTemplateId.AN_CU_HOME, True)],
)
def test_contract_snapshot_is_used_in_both_real_layouts(
    client: TestClient,
    auth: dict[str, str],
    mongo_database: Any,
    template: str,
    through_link: bool,
) -> None:
    building = create_building(client, auth, "Snapshot Building", address="99 Fixture Venue")
    room = create_room(client, auth, building_id=building["id"])
    url = settings_path(building["id"])
    payload = configured_settings(template)
    assert client.put(url, headers=auth, json=payload).status_code == 200
    if through_link:
        intake = _submitted(client, auth, room["id"])
        response = client.post(
            _path(Route.CONTRACT_INTAKE_APPROVE, intake["id"]),
            headers=auth,
            json={Field.REVISION: intake[Field.REVISION], **TERMS},
        )
        assert response.status_code == 200, response.text
        contract = response.json()["data"]
    else:
        contract = create_contract(client, auth, room["id"], electric_vehicles=1)

    contract_id = ObjectId(contract["id"])
    assert Field.CONTRACT_SETTINGS_SNAPSHOT not in contract
    snapshot = mongo_database[Collection.CONTRACTS].find_one({Field.ID: contract_id})[
        Field.CONTRACT_SETTINGS_SNAPSHOT
    ]
    assert snapshot == {**payload, "building_address": building["address"]}

    document_url = f"{API}{Route.CONTRACT_DOCUMENT.format(contract_id=contract['id'])}"
    mongo_database[Collection.CONTRACTS].update_one(
        {Field.ID: ObjectId(contract["id"])},
        {"$set": {Field.CREATED_AT: datetime(2020, 1, 1, tzinfo=UTC)}},
    )
    exported = client.get(document_url, headers=auth)
    assert exported.status_code == 200, exported.text
    data = exported.content
    archive = entries(data)
    assert "docProps/" not in "".join(archive)
    assert b"docProps" not in archive["_rels/.rels"]
    assert b"docProps" not in archive["[Content_Types].xml"]
    assert "Party A Fixture" in paragraph_with(data, DocxField.PARTY_A_NAME)
    assert "000000123" in paragraph_with(data, DocxField.PARTY_A_ID)
    assert "42 Fixture Street" in paragraph_with(data, DocxField.PARTY_A_ADDRESS)
    assert "0901000200 / 0901000300" in paragraph_with(data, DocxField.PARTY_A_CONTACT)
    assert "000001234" in paragraph_with(data, DocxField.PARTY_A_ACCOUNT)
    assert contract["tenant_name"] in paragraph_with(data, DocxField.TENANT_NAME)
    assert contract["tenant_id_card"] in paragraph_with(data, DocxField.TENANT_ID_CARD)
    assert "99 Fixture Venue" in paragraph_with(data, DocxField.PREMISES_ADDRESS)
    printed = date.today()
    signed_on = paragraph_with(data, DocxField.SIGNED_ON)
    assert f"{printed:%d} tháng {printed:%m} năm {printed:%Y}" in signed_on
    assert "tại 99 Fixture Venue" in signed_on
    assert "tầng 1" in paragraph_with(data, DocxField.ROOM_AND_FLOOR)
    if through_link:
        assert "VNĐ/xe/tháng" in paragraph_with(data, DocxField.AN_CU_HOME_EV_FEE)
        assert "…………" in paragraph_with(data, DocxField.AN_CU_HOME_LAST_FEE)
    else:
        assert "× 1 xe" in paragraph_with(data, DocxField.EV_FEE)

    assert client.put(url, headers=auth, json=BuildingSettings().model_dump()).status_code == 200
    assert client.get(document_url, headers=auth).content == data


@pytest.mark.parametrize("private_template", [False, True])
def test_legacy_contract_ignores_new_building_settings(
    client: TestClient,
    auth: dict[str, str],
    mongo_database: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    private_template: bool,
) -> None:
    path = tmp_path / "legacy.docx" if private_template else None
    if path is not None:
        historical = DocxTemplate(template_bytes()).fill(
            [FieldFill(DocxField.PARTY_A_NAME, ("Historical Party A",))]
        )
        path.write_bytes(historical)
    monkeypatch.setattr(settings, "legacy_contract_template_path", path)
    room = create_room(client, auth)
    contract = create_contract(client, auth, room["id"])
    mongo_database[Collection.CONTRACTS].update_one(
        {Field.ID: ObjectId(contract["id"])}, {"$unset": {Field.CONTRACT_SETTINGS_SNAPSHOT: ""}}
    )
    document = f"{API}{Route.CONTRACT_DOCUMENT.format(contract_id=contract['id'])}"
    before = client.get(document, headers=auth)
    assert before.status_code == 200
    party = paragraph_with(before.content, DocxField.PARTY_A_NAME)
    assert ("Historical Party A" in party) == private_template
    if not private_template:
        assert "0839 930 808" in paragraph_with(before.content, DocxField.PARTY_A_CONTACT)
        assert "880336551" in paragraph_with(before.content, DocxField.PARTY_A_ACCOUNT)
    assert (
        client.put(
            settings_path(room["building_id"]), headers=auth, json=configured_settings()
        ).status_code
        == 200
    )
    assert client.get(document, headers=auth).content == before.content


def test_new_contract_preserves_address_of_unconfigured_default_building(
    client: TestClient, auth: dict[str, str]
) -> None:
    catalog = client.get(f"{API}{Route.BUILDINGS}", headers=auth)
    assert catalog.status_code == 200
    building = next(
        item for item in catalog.json()["data"] if item["name"] == Business.DEFAULT_BUILDING_NAME
    )
    assert building["address"] is None
    room = create_room(client, auth, building_id=building["id"])
    contract = create_contract(client, auth, room["id"])
    document = f"{API}{Route.CONTRACT_DOCUMENT.format(contract_id=contract['id'])}"
    exported = client.get(document, headers=auth)
    assert exported.status_code == 200
    for field in (
        DocxField.SIGNED_ON,
        DocxField.PREMISES_ADDRESS,
        DocxField.HANDOVER_ADDRESS,
        DocxField.RULES_ADDRESS,
    ):
        assert Business.LEGACY_BUILDING_ADDRESS in paragraph_with(exported.content, field)
