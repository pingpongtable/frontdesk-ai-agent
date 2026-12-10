"""Patient details in the booking flow: consent, validation, eligibility, saved details,
add-on suggestions and ID masking."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from app.models import AddOn, EndUser, Package
from app.services import patients
from tests.test_api import setup_install, widget_session

ADULT = {
    "full_name": "Dewi Lestari", "date_of_birth": "1985-06-01", "gender": "female",
    "phone": "+62 811 0000 0005", "email": "dewi@example.co.id", "nationality": "Indonesian",
    "passport_number": "E1234567", "consent": True,
}  # fmt: skip


def test_masking() -> None:
    assert patients.mask_id("S1234567A") == "S*****67A"
    assert patients.mask_ids("My NRIC is S1234567A") == "My NRIC is S****567A"
    assert patients.mask_ids("passport E12345678 please") == "passport E*****678 please"
    assert patients.mask_ids("call +65 9123 4567") == "call +65 9123 4567"  # phones untouched
    assert patients.mask_id("E12345678") == "E*****678"


def test_validation_rules() -> None:
    women = Package(workspace_id=None, name="Women's Wellness", price=Decimal(1), min_age=21,  # type: ignore[arg-type]
                    gender="female")  # fmt: skip
    ok = patients.DetailsInput("Dewi Lestari", date(1985, 6, 1), "female", "+62 811 0000 0005",
                               "d@example.com", "Indonesian", "E1234567")  # fmt: skip
    patients.validate(ok, women)
    cases: list[tuple[dict[str, Any], str]] = [
        ({"passport_number": None}, "passport_number"),
        ({"date_of_birth": date(2015, 1, 1)}, "date_of_birth"),  # under 21
        ({"gender": "male"}, "gender"),
        ({"phone": "123"}, "phone"),
        ({"email": "not-an-email"}, "email"),
        ({"date_of_birth": date(2999, 1, 1)}, "date_of_birth"),
    ]
    for change, field in cases:
        with pytest.raises(patients.DetailsError) as info:
            patients.validate(patients.DetailsInput(**{**ok.__dict__, **change}), women)
        assert field in info.value.errors
    local = patients.DetailsInput(**{**ok.__dict__, "nationality": "Singaporean",
                                     "passport_number": None})  # fmt: skip
    patients.validate(local, None)  # residents need no passport


def test_add_on_suggestions_fit_package_and_patient() -> None:
    pkg = "pkg-1"
    user = EndUser(workspace_id=None, gender="male", date_of_birth=date(1990, 1, 1))  # type: ignore[arg-type]
    add_ons = [
        AddOn(workspace_id=None, name="Mammogram", price=Decimal(135), gender="female", min_age=40),  # type: ignore[arg-type]
        AddOn(
            workspace_id=None,
            name="Stress test",
            price=Decimal(220),
            package_id=pkg,  # type: ignore[arg-type]
            suggest_reason="Pairs with the ECG",
        ),  # fmt: skip
        AddOn(workspace_id=None, name="Other package only", price=Decimal(1), package_id="x"),  # type: ignore[arg-type]
        AddOn(
            workspace_id=None,
            name="Vitamin D",
            price=Decimal(45),
            suggest_reason="Common deficiency",
        ),  # type: ignore[arg-type]
        AddOn(workspace_id=None, name="Flu jab", price=Decimal(38)),  # type: ignore[arg-type]
        AddOn(workspace_id=None, name="Senior bone scan", price=Decimal(90), min_age=60),  # type: ignore[arg-type]
    ]
    out = patients.suggest_add_ons(add_ons, pkg, user, chosen=[])
    names = [o["name"] for o in out]
    assert names == ["Stress test", "Vitamin D", "Flu jab"]  # package-specific first, max 3
    woman = EndUser(workspace_id=None, gender="female", date_of_birth=date(1980, 1, 1))  # type: ignore[arg-type]
    ranked = [o["name"] for o in patients.suggest_add_ons(add_ons, "other", woman, chosen=[])]
    assert ranked[0] == "Mammogram"  # aimed at her age and gender, ahead of cheaper extras
    assert out[0]["reason"] == "Pairs with the ECG" and out[0]["price"] == "SGD 220.00"


async def _held(client: AsyncClient, headers: dict[str, str], owner: dict[str, str]) -> str:
    from tests.test_api import _bookable

    pkg_id, _ = await _bookable(client, owner)
    slots = (await client.get("/api/widget/slots", headers=headers, params={"days": 7})).json()
    slot = next(s for s in slots if s["remaining"] > 0)
    hold = await client.post("/api/widget/holds", headers=headers,
                             json={"slot_id": slot["id"], "package_id": pkg_id})  # fmt: skip
    return str(hold.json()["hold"]["hold_id"])


async def test_details_need_consent_and_returning_customers_reuse_them(client: AsyncClient) -> None:
    owner = await setup_install(client)
    pickup = {"name": "Airport pickup", "price": "60", "suggest_reason": "Arriving from overseas"}
    await client.post("/api/add-ons", headers=owner, json=pickup)
    headers, _ = await widget_session(client, anonymous_id="dewi")
    hold_id = await _held(client, headers, owner)
    url = f"/api/widget/holds/{hold_id}/details"
    r = await client.put(url, headers=headers, json={**ADULT, "consent": False})
    assert r.status_code == 422 and "consent" in r.json()["detail"]
    r = await client.put(url, headers=headers, json={**ADULT, "passport_number": ""})
    assert r.status_code == 422 and "passport_number" in r.json()["detail"]
    r = await client.put(url, headers=headers, json=ADULT)
    card = r.json()["hold"]
    assert card["patient"]["passport_number"] == "E****567"
    assert card["step"] == "add_ons" and card["suggestions"][0]["name"] == "Airport pickup"
    add = await client.put(f"/api/widget/holds/{hold_id}/add-ons", headers=headers,
                           json={"add_on_ids": [card["suggestions"][0]["id"]]})  # fmt: skip
    assert add.json()["hold"]["step"] == "confirm" and add.json()["hold"]["total"] == "SGD 248.00"
    booked = await client.post(f"/api/widget/holds/{hold_id}/confirm", headers=headers)
    assert booked.status_code == 200
    me = (await client.get("/api/widget/me", headers=headers)).json()
    assert me["saved"] and me["passport_number"] == "E****567"

    # Same visitor, next booking: confirm saved details instead of retyping.
    headers2, _ = await widget_session(client, anonymous_id="dewi")
    slots = (await client.get("/api/widget/slots", headers=headers2, params={"days": 7})).json()
    slot = next(s for s in slots if s["remaining"] > 0)
    hold2 = (await client.post("/api/widget/holds", headers=headers2,
                               json={"slot_id": slot["id"]})).json()["hold"]  # fmt: skip
    assert hold2["step"] == "details" and hold2["patient"]["saved"]
    r = await client.put(f"/api/widget/holds/{hold2['hold_id']}/details", headers=headers2,
                         json={"use_saved": True})  # fmt: skip
    assert r.status_code == 200 and r.json()["hold"]["step"] in ("add_ons", "confirm")


async def test_id_numbers_are_masked_in_stored_chat(client: AsyncClient) -> None:
    await setup_install(client)
    headers, convo = await widget_session(client)
    await client.post(f"/api/widget/conversations/{convo}/messages", headers=headers,
                      json={"text": "My NRIC is S1234567A"})  # fmt: skip
    history = (
        await client.get(f"/api/widget/conversations/{convo}/messages", headers=headers)
    ).json()
    assert history["messages"][0]["text"] == "My NRIC is S****567A"


async def test_booking_step_is_saved_on_the_chat_message(client: AsyncClient) -> None:
    """Reloading the chat (or the widget's polling) must show the current step."""
    owner = await setup_install(client)
    headers, convo = await widget_session(client)
    from tests.test_api import _bookable

    pkg_id, _ = await _bookable(client, owner)
    slots = (await client.get("/api/widget/slots", headers=headers, params={"days": 7})).json()
    slot = next(s for s in slots if s["remaining"] > 0)
    hold = (
        await client.post(
            "/api/widget/holds", headers=headers,
            json={"slot_id": slot["id"], "package_id": pkg_id, "conversation_id": convo},
        )
    ).json()["hold"]  # fmt: skip
    await client.put(f"/api/widget/holds/{hold['hold_id']}/details", headers=headers, json=ADULT)
    history = (
        await client.get(f"/api/widget/conversations/{convo}/messages", headers=headers)
    ).json()
    cards = [c for m in history["messages"] for c in m["cards"] if c["type"] == "hold"]
    assert cards and cards[-1]["step"] != "details" and cards[-1]["patient"]["saved"]
