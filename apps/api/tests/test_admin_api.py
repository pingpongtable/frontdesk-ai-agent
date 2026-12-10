"""Admin endpoints behind the staff console."""

import io
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from httpx import AsyncClient

from tests.test_api import _bookable, setup_install, widget_session


async def login(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    r = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def add_staff(client: AsyncClient, owner: dict[str, str], role: str) -> tuple[str, dict]:
    email = f"{role}@example.com"
    r = await client.post(
        "/api/accounts", headers=owner,
        json={"email": email, "full_name": role.title(), "role": role, "password": "p" * 10},
    )  # fmt: skip
    return r.json()["id"], await login(client, email, "p" * 10)


async def test_team_management_rules(client: AsyncClient) -> None:
    owner = await setup_install(client)
    admin_id, admin = await add_staff(client, owner, "admin")
    agent_id, _ = await add_staff(client, owner, "agent")
    me = (await client.get("/api/auth/me", headers=owner)).json()
    # An admin cannot touch the owner; nobody can disable themselves.
    r = await client.patch(f"/api/accounts/{me['id']}", headers=admin, json={"is_active": False})
    assert r.status_code == 403
    r = await client.patch(f"/api/accounts/{me['id']}", headers=owner, json={"is_active": False})
    assert r.status_code == 409
    r = await client.patch(f"/api/accounts/{agent_id}", headers=admin, json={"role": "admin"})
    assert r.json()["role"] == "admin"
    temp = (await client.post(f"/api/accounts/{agent_id}/reset-password", headers=admin)).json()
    await login(client, "agent@example.com", temp["temporary_password"])
    r = await client.post(
        "/api/auth/password", headers=admin,
        json={"current_password": "p" * 10, "new_password": "n" * 10},
    )  # fmt: skip
    assert r.status_code == 200
    await login(client, "admin@example.com", "n" * 10)
    assert admin_id


async def test_customers_list_detail_tags_and_erasure(client: AsyncClient) -> None:
    owner = await setup_install(client)
    headers, convo = await widget_session(client, name="Dewi Lestari", locale="id")
    await client.post(
        f"/api/widget/conversations/{convo}/messages", headers=headers,
        json={"text": "Halo, email saya dewi@example.co.id"},
    )  # fmt: skip
    await widget_session(client, name="Jason Tan", locale="en")
    listing = (await client.get("/api/end-users", headers=owner, params={"q": "dewi"})).json()
    assert listing["total"] == 1
    dewi = listing["items"][0]
    assert dewi["email"] == "dewi@example.co.id" and dewi["locale"] == "id"
    r = await client.patch(
        f"/api/end-users/{dewi['id']}", headers=owner,
        json={"tags": ["International", " VIP ", "International"], "country": "Indonesia"},
    )  # fmt: skip
    assert r.json()["tags"] == ["International", "VIP"]
    tagged = (await client.get("/api/end-users", headers=owner, params={"tag": "VIP"})).json()
    assert [u["name"] for u in tagged["items"]] == ["Dewi Lestari"]
    detail = (await client.get(f"/api/end-users/{dewi['id']}", headers=owner)).json()
    assert detail["conversations"][0]["messages"] >= 2
    erased = (await client.delete(f"/api/end-users/{dewi['id']}", headers=owner)).json()
    assert erased["messages_deleted"] >= 2
    after = (await client.get(f"/api/end-users/{dewi['id']}", headers=owner)).json()
    assert after["user"]["name"] is None and after["conversations"] == []


async def test_inbox_views_takeover_and_hand_back(client: AsyncClient) -> None:
    owner = await setup_install(client)
    headers, convo = await widget_session(client, name="Rajesh")
    await client.post(
        f"/api/widget/conversations/{convo}/messages", headers=headers, json={"text": "Hello"}
    )
    inbox = (await client.get("/api/conversations", headers=owner)).json()
    assert inbox["counts"]["bot"] == 1 and inbox["items"][0]["last_message"]["role"] == "assistant"

    assert (
        await client.post(f"/api/widget/conversations/{convo}/handoff", headers=headers)
    ).json()["status"] == "handed_off"
    queue = (await client.get("/api/conversations?view=needs_person", headers=owner)).json()
    assert [c["id"] for c in queue["items"]] == [convo]

    r = await client.post(f"/api/conversations/{convo}/takeover", headers=owner)
    assert r.json()["view"] == "human"
    mine = (await client.get("/api/conversations?mine=true", headers=owner)).json()
    assert mine["items"][0]["assigned"] == "Grace"
    await client.post(f"/api/conversations/{convo}/messages", headers=owner, json={"text": "Hi!"})
    await client.post(f"/api/conversations/{convo}/release", headers=owner)
    detail = (await client.get(f"/api/conversations/{convo}", headers=owner)).json()
    roles = [m["role"] for m in detail["messages"]]
    assert "staff" in roles and roles.count("system") >= 2 and detail["view"] == "bot"
    # The bot answers again after hand back.
    again = await client.post(
        f"/api/widget/conversations/{convo}/messages", headers=headers, json={"text": "thanks"}
    )
    assert again.json()["reply"] is not None
    await client.post(f"/api/conversations/{convo}/close", headers=owner)
    closed = (await client.get("/api/conversations?view=closed", headers=owner)).json()
    assert closed["counts"]["closed"] == 1


def docx_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>",
        )
    return buf.getvalue()


@pytest.mark.parametrize(
    ("name", "data", "expect"),
    [
        ("parking.txt", b"Basement parking costs SGD 3 per hour.", "ready"),
        ("prices.csv", b"package,price\nEssential,188\nComprehensive,488\n", "ready"),
        ("hotels.docx", docx_bytes("Partner hotels are a five minute walk away."), "ready"),
        ("empty.txt", b"   ", "failed"),
    ],
)
async def test_kb_file_upload(client: AsyncClient, name: str, data: bytes, expect: str) -> None:
    owner = await setup_install(client)
    r = await client.post("/api/kb/upload", headers=owner, files={"file": (name, data)})
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["status"] == expect and doc["source_type"] == "file"
    if expect == "ready":
        assert doc["chunks"] >= 1


async def test_kb_image_needs_description_offline_and_bad_types(client: AsyncClient) -> None:
    owner = await setup_install(client)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    failed = (
        await client.post("/api/kb/upload", headers=owner, files={"file": ("map.png", png)})
    ).json()
    assert failed["status"] == "failed" and "description" in failed["error"]
    ok = await client.post(
        "/api/kb/upload", headers=owner, files={"file": ("map.png", png)},
        data={"description": "Floor map: the screening centre is on level 3, lift lobby B."},
    )  # fmt: skip
    assert ok.json()["status"] == "ready" and ok.json()["source_type"] == "image"
    bad = await client.post("/api/kb/upload", headers=owner, files={"file": ("x.exe", b"MZ")})
    assert bad.status_code == 415


async def test_kb_url_import_reingest_delete_and_test(client: AsyncClient) -> None:
    owner = await setup_install(client)
    pages = {"text": "<html><title>Payment FAQ</title><body><p>We accept PayNow.</p></body></html>"}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=pages["text"], headers={"content-type": "text/html"})

    client.app.state.http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))  # type: ignore[attr-defined]
    doc = (
        await client.post("/api/kb/url", headers=owner, json={"url": "https://example.com/pay"})
    ).json()
    assert doc["status"] == "ready" and doc["title"] == "Payment FAQ"

    result = (
        await client.post("/api/kb/test", headers=owner, json={"question": "Do you accept PayNow?"})
    ).json()
    assert result["outcome"] == "answered" and "PayNow" in result["answer"]
    assert result["sources"][0]["title"] == "Payment FAQ"

    pages["text"] = "<html><body><p>We accept PayNow and credit cards.</p></body></html>"
    again = (await client.post(f"/api/kb/documents/{doc['id']}/reingest", headers=owner)).json()
    assert again["characters"] > doc["characters"]
    listing = (await client.get("/api/kb/documents", headers=owner)).json()
    assert listing["counts"] == {"url": 1}
    await client.delete(f"/api/kb/documents/{doc['id']}", headers=owner)
    assert (await client.get("/api/kb/documents", headers=owner)).json()["items"] == []

    medical = (
        await client.post("/api/kb/test", headers=owner, json={"question": "I have chest pain"})
    ).json()
    assert medical["outcome"] == "guardrail"


async def test_agent_settings_and_widget_starters(client: AsyncClient) -> None:
    owner = await setup_install(client)
    r = await client.put(
        "/api/agent-config", headers=owner,
        json={
            "bot_name": "Jane Doe", "starters": ["Book a screening", " "],
            "fallback_models": ["openai/gpt-4o-mini", ""], "monthly_token_budget": 1000,
            "alert_percent": 75, "allowed_domains": ["moh.gov.sg"], "handoff_confidence": 0.7,
            "extra_instructions": "Be warm.",
        },
    )  # fmt: skip
    body = r.json()
    assert body["starters"] == ["Book a screening"] and body["fallback_models"] == [
        "openai/gpt-4o-mini"
    ]
    config = (await client.get("/api/widget/config")).json()
    assert config["bot_name"] == "Jane Doe" and config["starters"] == ["Book a screening"]


async def test_usage_summary_budget_and_import(client: AsyncClient) -> None:
    owner = await setup_install(client)
    await client.put(
        "/api/agent-config", headers=owner,
        json={"primary_model": "anthropic/claude-haiku-4.5", "monthly_token_budget": 1000},
    )  # fmt: skip
    rules: dict[str, Any] = {
        "days": 5, "seed": 1, "weekday_chats": [1, 2], "weekend_chats": [1, 1],
        "turns_per_chat": [1, 2],
        "models": [{"name": "anthropic/claude-haiku-4.5", "share": 1.0,
                    "prompt_tokens": [100, 200], "completion_tokens": [10, 20],
                    "usd_per_mtok_in": 1.0, "usd_per_mtok_out": 5.0}],
        "embeddings": {"model": "openai/text-embedding-3-small", "per_day_tokens": [10, 20],
                       "usd_per_mtok": 0.02},
    }  # fmt: skip
    imported = (await client.post("/api/usage/import", headers=owner, json={"rules": rules})).json()
    assert imported["imported"] >= 10
    summary = (await client.get("/api/usage/summary?days=7", headers=owner)).json()
    roles = {m["role"] for m in summary["by_model"]}
    assert roles == {"primary", "embeddings"}
    assert len(summary["by_day"]) == 7 and sum(d["primary"] for d in summary["by_day"]) > 0
    if summary["month"]["tokens"] >= 1000:  # import may straddle a month boundary
        assert summary["budget"]["alert"] and summary["budget"]["exhausted"]


async def test_usage_import_refused_in_production(client: AsyncClient) -> None:
    owner = await setup_install(client)
    client.app.state.chat_engine.settings.app_env = "production"  # type: ignore[attr-defined]
    r = await client.post("/api/usage/import", headers=owner, json={"rules": {}})
    assert r.status_code == 403


async def test_products_schedules_closures_and_appointments(client: AsyncClient) -> None:
    owner = await setup_install(client)
    pkg_id, doctor_id = await _bookable(client, owner)
    r = await client.patch(
        f"/api/packages/{pkg_id}", headers=owner,
        json={"eligibility": "Adults 18+", "is_active": False, "price": "199.00"},
    )  # fmt: skip
    assert r.json()["eligibility"] == "Adults 18+" and r.json()["price"] == "199.00"
    assert (await client.get("/api/widget/packages")).json() == []
    add_on = (
        await client.post("/api/add-ons", headers=owner, json={"name": "Vit D", "price": "45"})
    ).json()
    r = await client.patch(f"/api/add-ons/{add_on['id']}", headers=owner, json={"price": "50"})
    assert r.json()["price"] == "50.00"

    slots = (await client.get("/api/slots", headers=owner, params={"days": 7})).json()
    day = slots[0]["local_date"]
    closure = (
        await client.post(
            "/api/closures", headers=owner,
            json={"start_date": day, "end_date": day, "reason": "Public holiday"},
        )
    ).json()  # fmt: skip
    assert closure["slots_removed"] >= 1
    after = (await client.get("/api/slots", headers=owner, params={"days": 7})).json()
    assert all(s["local_date"] != day for s in after)
    regen = (await client.post("/api/slots/generate", headers=owner, json={"days": 7})).json()
    assert regen["created"] == 0  # closed day stays closed

    headers, _ = await widget_session(client, name="Wei Ling")
    me = (await client.get("/api/auth/me", headers=owner)).json()
    users = (await client.get("/api/end-users", headers=owner)).json()["items"]
    r = await client.post(
        "/api/appointments", headers=owner,
        json={"end_user_id": users[0]["id"], "slot_id": after[0]["id"], "package_id": pkg_id},
    )  # fmt: skip
    assert r.status_code == 201
    rows = (await client.get("/api/appointments", headers=owner)).json()
    assert rows[0]["source"] == "staff" and rows[0]["created_by"] == me["full_name"]
    assert rows[0]["customer"]["name"] == "Wei Ling" and rows[0]["total"] == "SGD 199.00"
    summary = (await client.get("/api/appointments/summary", headers=owner)).json()
    assert summary["upcoming"] == 1 and summary["from_chat"] == 0

    schedules = (await client.get("/api/schedules", headers=owner)).json()
    removed = (await client.delete(f"/api/schedules/{schedules[0]['id']}", headers=owner)).json()
    assert removed["slots_removed"] >= 0
    assert doctor_id and headers


def test_text_extraction_helpers() -> None:
    from app.services import extract

    title, text = extract.html_to_text(
        "<html><head><title>T</title><style>x{}</style></head><body><h1>Hi</h1>"
        "<script>bad()</script><p>Body text</p></body></html>"
    )
    assert title == "T" and "Body text" in text and "bad" not in text
    assert "Comprehensive" in extract.extract_file("p.csv", b"name,price\nComprehensive,488\n")
    with pytest.raises(extract.ExtractError):
        extract.extract_file("a.xyz", b"data")


async def test_url_import_refuses_private_addresses() -> None:
    from app.services import extract

    for url in ("http://127.0.0.1/admin", "http://localhost:8000/", "file:///etc/passwd"):
        with pytest.raises(extract.ExtractError):
            await extract.fetch_url(url)


async def test_appointment_dates_filter(client: AsyncClient) -> None:
    owner = await setup_install(client)
    today = datetime.now(UTC).date()
    r = await client.get(
        "/api/appointments", headers=owner,
        params={"date_from": today.isoformat(), "date_to": (today + timedelta(days=7)).isoformat()},
    )  # fmt: skip
    assert r.status_code == 200 and r.json() == []


async def test_kb_detail_download_and_citations(client: AsyncClient) -> None:
    owner = await setup_install(client)
    original = b"Valet parking costs SGD 7 per entry at the main entrance."
    doc = (
        await client.post("/api/kb/upload", headers=owner, files={"file": ("valet.txt", original)})
    ).json()
    text = (
        await client.post(
            "/api/kb/documents", headers=owner,
            json={"title": "Opening hours", "content": "We open at 7:30am on weekdays."},
        )
    ).json()  # fmt: skip
    headers, convo = await widget_session(client)
    await client.post(
        f"/api/widget/conversations/{convo}/messages", headers=headers,
        json={"text": "How much is valet parking?"},
    )  # fmt: skip

    detail = (await client.get(f"/api/kb/documents/{doc['id']}", headers=owner)).json()
    assert detail["uploaded_by"] == "Grace" and detail["has_original"]
    assert detail["chunks_detail"][0]["indexed"] and "SGD 7" in detail["content"]
    assert detail["cited_in"] and detail["cited_in"][0]["conversation_id"] == convo

    r = await client.get(f"/api/kb/documents/{doc['id']}/download", headers=owner)
    assert r.status_code == 200 and r.content == original
    assert "valet.txt" in r.headers["content-disposition"]
    r = await client.get(f"/api/kb/documents/{text['id']}/download", headers=owner)
    assert r.text == "We open at 7:30am on weekdays." and ".txt" in r.headers["content-disposition"]
    assert (await client.get(f"/api/kb/documents/{doc['id']}/download")).status_code == 401
