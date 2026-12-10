import json
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient

OWNER = {"email": "owner@example.com", "full_name": "Grace", "password": "s3cret-pass"}


async def setup_install(client: AsyncClient) -> dict[str, str]:
    r = await client.post(
        "/api/setup",
        json={"workspace": {"name": "Prominence", "timezone": "Asia/Singapore"}, "owner": OWNER},
    )
    assert r.status_code == 201, r.text
    r = await client.post(
        "/api/auth/login", json={"email": OWNER["email"], "password": OWNER["password"]}
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def widget_session(client: AsyncClient, **body: Any) -> tuple[dict[str, str], str]:
    r = await client.post("/api/widget/sessions", json=body)
    assert r.status_code == 201
    headers = {"Authorization": f"Bearer {r.json()['token']}"}
    convo = (await client.post("/api/widget/conversations", headers=headers)).json()
    return headers, convo["id"]


async def test_setup_runs_once_and_login_checks_password(client: AsyncClient) -> None:
    await setup_install(client)
    again = await client.post(
        "/api/setup",
        json={"workspace": {"name": "x"}, "owner": {**OWNER, "email": "b@example.com"}},
    )
    assert again.status_code == 409
    bad = await client.post("/api/auth/login", json={"email": OWNER["email"], "password": "nope"})
    assert bad.status_code == 401


async def test_roles_are_enforced(client: AsyncClient) -> None:
    owner = await setup_install(client)
    r = await client.post(
        "/api/accounts",
        headers=owner,
        json={
            "email": "agent@example.com",
            "full_name": "A",
            "role": "agent",
            "password": "x" * 10,
        },
    )
    assert r.status_code == 201 and "password_hash" not in r.json()
    login = await client.post(
        "/api/auth/login", json={"email": "agent@example.com", "password": "x" * 10}
    )
    agent = {"Authorization": f"Bearer {login.json()['access_token']}"}
    forbidden = await client.post(
        "/api/packages", headers=agent, json={"name": "P", "price": "1.00"}
    )
    assert forbidden.status_code == 403
    assert (await client.get("/api/packages")).status_code == 401
    assert (await client.get("/api/packages", headers=agent)).status_code == 200


async def test_widget_chat_json_and_handoff(client: AsyncClient) -> None:
    await setup_install(client)
    headers, convo_id = await widget_session(client, anonymous_id="visitor-1", locale="en")
    r = await client.post(
        f"/api/widget/conversations/{convo_id}/messages",
        headers=headers,
        json={"text": "I have chest pain right now, what could it be?"},
    )
    body = r.json()
    assert r.status_code == 200 and body["guardrail"] == "medical"
    assert "995" in body["reply"]["text"]

    r = await client.post(f"/api/widget/conversations/{convo_id}/handoff", headers=headers)
    assert r.json()["status"] == "handed_off"
    # Same anonymous id resumes the same customer and conversation.
    headers2, convo_id2 = await widget_session(client, anonymous_id="visitor-1")
    assert convo_id2 == convo_id
    history = (
        await client.get(f"/api/widget/conversations/{convo_id}/messages", headers=headers2)
    ).json()
    roles = [m["role"] for m in history["messages"]]
    assert roles[:2] == ["user", "assistant"] and "system" not in roles


async def test_widget_chat_streams_sse(client: AsyncClient) -> None:
    await setup_install(client)
    headers, convo_id = await widget_session(client)
    async with client.stream(
        "POST",
        f"/api/widget/conversations/{convo_id}/messages",
        headers={**headers, "Accept": "text/event-stream"},
        json={"text": "Hello"},
    ) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        raw = "".join([chunk async for chunk in r.aiter_text()])
    events = [
        (block.split("\n")[0][7:], json.loads(block.split("\n")[1][6:]))
        for block in raw.strip().split("\n\n")
    ]
    names = [e for e, _ in events]
    assert names[0] == "meta" and names[-1] == "done" and "delta" in names
    streamed = "".join(d["text"] for e, d in events if e == "delta")
    assert streamed == events[-1][1]["reply"]["text"]


async def test_knowledge_base_answer_with_sources(client: AsyncClient) -> None:
    owner = await setup_install(client)
    r = await client.post(
        "/api/kb/documents",
        headers=owner,
        json={
            "title": "Fasting",
            "content": "Fast for 10 hours before the Essential screening. Water is fine.",
        },
    )
    assert r.status_code == 201 and r.json()["status"] == "ready"
    headers, convo_id = await widget_session(client)
    reply = (
        await client.post(
            f"/api/widget/conversations/{convo_id}/messages",
            headers=headers,
            json={"text": "How long should I fast before the Essential screening?"},
        )
    ).json()["reply"]
    assert "10 hours" in reply["text"]
    assert reply["sources"][0]["title"] == "Fasting"


async def _bookable(client: AsyncClient, owner: dict[str, str]) -> tuple[str, str]:
    pkg = (
        await client.post(
            "/api/packages", headers=owner, json={"name": "Essential", "price": "188.00"}
        )
    ).json()
    clinic = (
        await client.post(
            "/api/clinics", headers=owner, json={"name": "Main", "timezone": "Asia/Singapore"}
        )
    ).json()
    doctor = (
        await client.post(
            "/api/doctors",
            headers=owner,
            json={"clinic_id": clinic["id"], "name": "Dr Tan", "languages": ["en"]},
        )
    ).json()
    tomorrow = (datetime.now(UTC) + timedelta(days=2)).weekday()
    for weekday in {tomorrow, (tomorrow + 1) % 7}:
        r = await client.post(
            "/api/schedules",
            headers=owner,
            json={
                "doctor_id": doctor["id"], "weekday": weekday, "start_time": "09:00",
                "end_time": "10:00", "capacity_per_slot": 1,
            },
        )  # fmt: skip
        assert r.status_code == 201
    assert (await client.post("/api/slots/generate", headers=owner, json={"days": 7})).json()[
        "created"
    ] >= 2
    return pkg["id"], doctor["id"]


async def test_widget_booking_flow_hold_confirm_and_staff_takeover(client: AsyncClient) -> None:
    owner = await setup_install(client)
    pkg_id, _ = await _bookable(client, owner)
    headers, convo_id = await widget_session(client)
    slots = (await client.get("/api/widget/slots", headers=headers, params={"days": 7})).json()
    slot = next(s for s in slots if s["remaining"] > 0)

    hold = await client.post(
        "/api/widget/holds",
        headers=headers,
        json={"slot_id": slot["id"], "package_id": pkg_id, "conversation_id": convo_id},
    )
    assert hold.status_code == 201
    hold_card = hold.json()["hold"]
    assert hold_card["total"] == "SGD 188.00"

    early = await client.post(f"/api/widget/holds/{hold_card['hold_id']}/confirm", headers=headers)
    assert early.status_code == 409  # patient details come first
    details = await client.put(
        f"/api/widget/holds/{hold_card['hold_id']}/details", headers=headers,
        json={"full_name": "Tan Wei Ling", "date_of_birth": "1988-04-02", "gender": "female",
              "phone": "+65 9000 0000", "email": "wl@example.com", "nationality": "Singaporean",
              "consent": True},
    )  # fmt: skip
    assert details.status_code == 200, details.text
    assert details.json()["hold"]["step"] in ("add_ons", "confirm")

    other_headers, _ = await widget_session(client)
    taken = await client.post(
        "/api/widget/holds", headers=other_headers, json={"slot_id": slot["id"]}
    )
    assert taken.status_code == 409

    booked = await client.post(
        f"/api/widget/holds/{hold_card['hold_id']}/confirm",
        headers=headers,
        json={"name": "Wei Ling", "phone": "+6590000000"},
    )
    assert booked.status_code == 200
    assert booked.json()["appointment"]["status"] == "confirmed"
    assert booked.json()["appointment"]["reference"].startswith("PH-")
    appts = (await client.get("/api/appointments", headers=owner)).json()
    assert appts[0]["patient"]["full_name"] == "Tan Wei Ling"

    # Staff take over: the bot stops answering.
    staff = await client.post(
        f"/api/conversations/{convo_id}/messages", headers=owner, json={"text": "Hi, Grace here"}
    )
    assert staff.status_code == 201
    quiet = await client.post(
        f"/api/widget/conversations/{convo_id}/messages", headers=headers, json={"text": "thanks"}
    )
    assert quiet.json()["reply"] is None and quiet.json()["status"] == "handed_off"


async def test_widget_cannot_read_someone_elses_conversation(client: AsyncClient) -> None:
    await setup_install(client)
    _, convo_id = await widget_session(client)
    stranger, _ = await widget_session(client)
    r = await client.get(f"/api/widget/conversations/{convo_id}/messages", headers=stranger)
    assert r.status_code == 404


async def test_offline_booking_shows_the_package_picker(client: AsyncClient) -> None:
    """The booking skill gets passages and a lookup tool; it must still offer packages."""
    owner = await setup_install(client)
    await client.post("/api/packages", headers=owner, json={"name": "Essential", "price": "188"})
    headers, convo = await widget_session(client)
    r = await client.post(
        f"/api/widget/conversations/{convo}/messages",
        headers=headers,
        json={"text": "I'd like to book a health screening appointment"},
    )
    cards = r.json()["reply"]["cards"]
    assert any(c["type"] == "packages" for c in cards), cards
