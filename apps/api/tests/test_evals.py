"""The eval cases that are decided without a model (guardrails, handoff, injection) must
pass in CI with offline models; the rest are run live with evals_runner.py."""

import pytest
from httpx import AsyncClient

from evals_runner import check, load_cases, outcome_of, run
from tests.test_api import setup_install

OFFLINE = [c for c in load_cases() if c.get("offline")]


def test_cases_are_well_formed() -> None:
    cases = load_cases()
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)) and len(cases) >= 25
    outcomes = {"answered", "not_sure", "guardrail", "refused", "handoff", "booking"}
    for c in cases:
        want = c["outcome"] if isinstance(c["outcome"], list) else [c["outcome"]]
        assert set(want) <= outcomes, c["id"]
        assert c["question"].strip()
    languages = {c.get("reply_language", "en") for c in cases}
    assert languages >= {"en", "zh", "ms", "ta", "id"}


def test_outcome_and_checks() -> None:
    answered = {
        "reply": {"text": "Essential is SGD 188.", "sources": [{"title": "Price list (current)"}]}
    }
    case = {
        "outcome": "answered",
        "include_any": ["188"],
        "exclude": ["178"],
        "sources_any": ["current"],
    }
    assert outcome_of(answered) == "answered" and check(case, answered, "answered") == []
    wrong = {"reply": {"text": "It is SGD 178.", "sources": [{"title": "Price list (superseded)"}]}}
    assert len(check(case, wrong, outcome_of(wrong))) == 3
    assert outcome_of({"guardrail": "medical", "reply": {"text": "call 995"}}) == "guardrail"
    assert outcome_of({"handoff": True, "reply": {"text": "connecting"}}) == "handoff"
    assert outcome_of({"reply": {"text": "I'm not sure about that."}}) == "not_sure"


@pytest.mark.parametrize("case", OFFLINE, ids=[c["id"] for c in OFFLINE])
async def test_offline_case(client: AsyncClient, case: dict) -> None:  # type: ignore[type-arg]
    await setup_install(client)
    [result] = await run(client, [case])
    assert result.passed, result.problems
