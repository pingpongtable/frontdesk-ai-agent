"""Checks the seed fixtures are well-formed and every cross-reference resolves.
Runs in the normal suite; it does not need a server."""

from tests.seed_data import SEED_DIR, load

STATUSES = {"pending", "confirmed", "rescheduled", "cancelled", "completed", "no-show"}
LANGUAGES = {"en", "zh", "ms", "ta", "id"}


def refs(items: list[dict]) -> set[str]:
    out = [i["ref"] for i in items]
    assert len(out) == len(set(out)), "duplicate ref"
    return set(out)


def test_cross_references_resolve() -> None:
    accounts = refs(load("accounts")["accounts"])
    catalog = load("catalog")
    packages, add_ons = refs(catalog["packages"]), refs(catalog["add_ons"])
    clinics_file = load("clinics")
    clinics, doctors = refs(clinics_file["clinics"]), refs(clinics_file["doctors"])
    customers = refs(load("customers")["customers"])
    convs = load("conversations")["conversations"]
    conversations = refs(convs)
    appts = load("appointments")["appointments"]
    appointments = refs(appts)
    tickets_file = load("tickets")
    tickets = refs(tickets_file["tickets"])

    assert {d["clinic"] for d in clinics_file["doctors"]} <= clinics
    assert {s["doctor"] for s in clinics_file["schedules"]} <= doctors
    assert {a["package"] for a in catalog["add_ons"] if "package" in a} <= packages
    for c in convs:
        assert c["customer"] in customers
        assert c.get("handoff_to", "agent_siti") in accounts
    for a in appts:
        assert a["customer"] in customers and a["doctor"] in doctors
        assert a["package"] in packages and set(a.get("add_ons", [])) <= add_ons
        assert a.get("conversation", conversations and next(iter(conversations))) in conversations
    for t in tickets_file["tickets"]:
        assert t["customer"] in customers and t["assignee"] in accounts
        assert t.get("appointment", next(iter(appointments))) in appointments
    for f in tickets_file["follow_ups"]:
        assert f["assignee"] in accounts
        assert f.get("ticket", next(iter(tickets))) in tickets


def test_coverage_of_demo_scenarios() -> None:
    assert {a["status"] for a in load("appointments")["appointments"]} == STATUSES
    assert {c["language"] for c in load("conversations")["conversations"]} == LANGUAGES
    roles = {a["role"] for a in load("accounts")["accounts"]}
    assert roles == {"owner", "admin", "agent"}
    for doc in load("kb")["documents"]:
        assert (SEED_DIR / doc["file"]).is_file(), doc["file"]
    for p in load("catalog")["packages"]:
        assert p["currency"] == "SGD" and float(p["price"]) > 0
