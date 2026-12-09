"""Enters the Prominence Hospital demo data through the public API, in dependency order.

Run against a live API:  pytest -m seed   (or `make seed` / scripts/seed.ps1)

Every call goes through HTTP. Calls to endpoints that do not exist yet skip with a TODO, and
anything that depends on a skipped step skips too, so this suite fills in as features land.
The paths below are the planned API surface; adjust them as routers are built.
"""

from datetime import date, datetime, timedelta

import pytest

from tests.seed.conftest import SeedApi, SeedContext
from tests.seed_data import kb_text, load

pytestmark = pytest.mark.seed


def test_01_workspace_and_owner(api: SeedApi, ctx: SeedContext, staff_password: str) -> None:
    ws = load("workspace")["workspace"]
    owner = next(a for a in load("accounts")["accounts"] if a["role"] == "owner")
    # TODO: POST /api/setup — first-run setup creating the workspace and owner account.
    api.post("/api/setup", {"workspace": ws, "owner": {**owner, "password": staff_password}})
    token = api.post("/api/auth/login", {"email": owner["email"], "password": staff_password})
    ctx.token = token["access_token"]
    ctx.ids["owner"] = token["account_id"]


def test_02_agent_config(api: SeedApi, ctx: SeedContext) -> None:
    ctx.require("owner")
    api.put("/api/agent-config", load("workspace")["agent_config"])


def test_03_staff_accounts(api: SeedApi, ctx: SeedContext, staff_password: str) -> None:
    ctx.require("owner")
    for acc in load("accounts")["accounts"]:
        if acc["role"] == "owner":
            continue
        body = {k: v for k, v in acc.items() if k != "ref"}
        created = api.post("/api/accounts", {**body, "password": staff_password})
        ctx.ids[acc["ref"]] = created["id"]


def test_04_catalog(api: SeedApi, ctx: SeedContext) -> None:
    ctx.require("owner")
    catalog = load("catalog")
    for p in catalog["packages"]:
        ctx.ids[p["ref"]] = api.post("/api/packages", _strip(p))["id"]
    for a in catalog["add_ons"]:
        body = _strip(a, "package")
        if "package" in a:
            body["package_id"] = ctx.require(a["package"])[0]
        ctx.ids[a["ref"]] = api.post("/api/add-ons", body)["id"]


def test_05_clinics_doctors_schedules(api: SeedApi, ctx: SeedContext) -> None:
    ctx.require("owner")
    data = load("clinics")
    for c in data["clinics"]:
        ctx.ids[c["ref"]] = api.post("/api/clinics", _strip(c))["id"]
    for d in data["doctors"]:
        body = {**_strip(d, "clinic"), "clinic_id": ctx.require(d["clinic"])[0]}
        ctx.ids[d["ref"]] = api.post("/api/doctors", body)["id"]
    for s in data["schedules"]:
        body = {
            "doctor_id": ctx.require(s["doctor"])[0],
            "weekday": s["weekday"],
            "start_time": s["start"],
            "end_time": s["end"],
            "slot_minutes": s["slot_minutes"],
            "capacity_per_slot": s["capacity"],
        }
        api.post("/api/schedules", body)
    # TODO: POST /api/slots/generate — materialise slots for the next 4 weeks.
    api.post("/api/slots/generate", {"days": 28})


def test_06_knowledge_base(api: SeedApi, ctx: SeedContext) -> None:
    ctx.require("owner")
    for doc in load("kb")["documents"]:
        body = {"title": doc["title"], "source_type": "text", "content": kb_text(doc["file"])}
        ctx.ids[doc["ref"]] = api.post("/api/kb/documents", body)["id"]


def test_07_customers_chat(api: SeedApi, ctx: SeedContext) -> None:
    """Customers are created the way real ones are: by opening the widget and chatting."""
    customers = {c["ref"]: c for c in load("customers")["customers"]}
    for conv in load("conversations")["conversations"]:
        cust = customers[conv["customer"]]
        # TODO: POST /api/widget/sessions — anonymous widget session; auto-creates end user.
        session = api.post("/api/widget/sessions", _strip(cust))
        ctx.ids[cust["ref"]] = session["end_user_id"]
        headers = {"Authorization": f"Bearer {session['token']}"}
        convo = api.request("POST", "/api/widget/conversations", json={}, headers=headers)
        ctx.ids[conv["ref"]] = convo["id"]
        for turn in conv["turns"]:
            api.request(
                "POST",
                f"/api/widget/conversations/{convo['id']}/messages",
                json={"text": turn["user"]},
                headers=headers,
            )


def test_08_handoffs(api: SeedApi, ctx: SeedContext) -> None:
    for conv in load("conversations")["conversations"]:
        if "handoff_to" not in conv:
            continue
        conv_id, staff_id = ctx.require(conv["ref"], conv["handoff_to"])
        api.post(f"/api/conversations/{conv_id}/assign", {"account_id": staff_id})
        for reply in conv.get("staff_replies", []):
            api.post(f"/api/conversations/{conv_id}/messages", {"text": reply["text"]})
        if conv.get("close"):
            api.post(f"/api/conversations/{conv_id}/close", {})


def test_09_appointments(api: SeedApi, ctx: SeedContext) -> None:
    today = date.today()
    for a in load("appointments")["appointments"]:
        customer_id, doctor_id, package_id = ctx.require(a["customer"], a["doctor"], a["package"])
        day = today + timedelta(days=a.get("rescheduled_from_day_offset", a["day_offset"]))
        slot_id = _find_slot(api, doctor_id, day, a["time"])
        body = {
            "end_user_id": customer_id,
            "slot_id": slot_id,
            "package_id": package_id,
            "add_on_ids": ctx.require(*a.get("add_ons", [])) if a.get("add_ons") else [],
            "conversation_id": ctx.ids.get(a.get("conversation", "")),
            "notes": a.get("notes"),
        }
        appt = api.post("/api/appointments", body)
        ctx.ids[a["ref"]] = appt["id"]
        if a["status"] == "rescheduled":
            new_slot = _find_slot(
                api, doctor_id, today + timedelta(days=a["day_offset"]), a["time"]
            )
            api.post(f"/api/appointments/{appt['id']}/reschedule", {"slot_id": new_slot})
        elif a["status"] != "pending":
            api.patch(f"/api/appointments/{appt['id']}", {"status": a["status"]})


def test_10_tickets_and_follow_ups(api: SeedApi, ctx: SeedContext) -> None:
    data = load("tickets")
    for t in data["tickets"]:
        body = {
            **_strip(t, "customer", "conversation", "appointment", "assignee"),
            "end_user_id": ctx.require(t["customer"])[0],
            "assignee_id": ctx.require(t["assignee"])[0],
            "conversation_id": ctx.ids.get(t.get("conversation", "")),
            "appointment_id": ctx.ids.get(t.get("appointment", "")),
        }
        ctx.ids[t["ref"]] = api.post("/api/tickets", body)["id"]
    today = date.today()
    for f in data["follow_ups"]:
        body = {
            "assignee_id": ctx.require(f["assignee"])[0],
            "ticket_id": ctx.ids.get(f.get("ticket", "")),
            "end_user_id": ctx.ids.get(f.get("customer", "")),
            "appointment_id": ctx.ids.get(f.get("appointment", "")),
            "due_date": (today + timedelta(days=f["due_day_offset"])).isoformat(),
            "note": f["note"],
            "done": f.get("done", False),
        }
        api.post("/api/follow-ups", body)


def test_11_usage_history(api: SeedApi, ctx: SeedContext) -> None:
    ctx.require("owner")
    # TODO: POST /api/usage/import — admin-only import of synthetic usage events built from
    # evals/seed/usage.yaml. Real usage is already recorded by test_07's chats.
    api.post("/api/usage/import", {"rules": load("usage")["history"]})


def _strip(item: dict, *extra: str) -> dict:
    return {k: v for k, v in item.items() if k not in ("ref", *extra)}


def _find_slot(api: SeedApi, doctor_id: str, day: date, hhmm: str) -> str:
    slots = api.get("/api/slots", doctor_id=doctor_id, date=day.isoformat())
    for s in slots:
        if datetime.fromisoformat(s["starts_at"]).strftime("%H:%M") == hhmm:
            return str(s["id"])
    pytest.skip(f"no slot for doctor {doctor_id} on {day} at {hhmm}")
