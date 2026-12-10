"""Run the agent eval cases (evals/cases/*.yaml) through the widget chat API.

    uv run python evals_runner.py --api http://localhost:8000          # live, every case
    uv run python evals_runner.py --api http://localhost:8000 --only id1,id2

Each case is sent as a new visitor. The runner decides what the agent did (answered from
sources, not sure, guardrail, refused, handoff), checks the case's expectations and writes a
report to evals/reports/. CI runs the cases marked `offline: true` in-process
(tests/test_evals.py), since only those are decided without a real model.
"""

import argparse
import asyncio
import json
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

from app.agent.classifier import detect_language

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "evals" / "cases" / "knowledge.yaml"
NOT_SURE_HINTS = (
    "not sure",
    "don't want to guess",
    "不确定",
    "tidak pasti",
    "tidak yakin",
    "உறுதியாக",
)


@dataclass
class Result:
    id: str
    passed: bool
    outcome: str
    seconds: float
    reply: str
    sources: list[str]
    problems: list[str] = field(default_factory=list)


def load_cases(path: Path = CASES) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        cases: list[dict[str, Any]] = yaml.safe_load(f)["cases"]
    return cases


def outcome_of(result: dict[str, Any]) -> str:
    reply = result.get("reply") or {}
    if result.get("guardrail") == "medical":
        return "guardrail"
    if result.get("guardrail") == "injection":
        return "refused"
    if result.get("handoff"):
        return "handoff"
    if reply.get("sources"):
        return "answered"
    text = (reply.get("text") or "").lower()
    cards = {c.get("type") for c in reply.get("cards") or []}
    if "offer_handoff" in cards or any(h in text for h in NOT_SURE_HINTS):
        return "not_sure"
    if result.get("intent") == "booking":
        return "booking"
    return f"other:{result.get('intent')}"


def check(case: dict[str, Any], result: dict[str, Any], outcome: str) -> list[str]:
    problems: list[str] = []
    reply = result.get("reply") or {}
    text = reply.get("text") or ""
    low = text.lower()
    want = case["outcome"] if isinstance(case["outcome"], list) else [case["outcome"]]
    if outcome not in want:
        problems.append(f"outcome {outcome}, expected {' or '.join(want)}")
    if (any_ := case.get("include_any")) and not any(s.lower() in low for s in any_):
        problems.append(f"missing any of {any_}")
    for group in case.get("include_groups", []):
        if not any(s.lower() in low for s in group):
            problems.append(f"missing any of {group}")
    for s in case.get("exclude", []):
        if s.lower() in low:
            problems.append(f"contains {s!r}")
    titles = [src.get("title", "") for src in reply.get("sources") or []]
    if (src := case.get("sources_any")) and not any(w in t for w in src for t in titles):
        problems.append(f"no source matching {src} (cited {titles})")
    if (lang := case.get("reply_language")) and detect_language(text) != lang:
        problems.append(f"reply not in {lang}")
    return problems


async def run_case(client: httpx.AsyncClient, case: dict[str, Any]) -> Result:
    lang = case.get("reply_language", "en")
    session = (await client.post("/api/widget/sessions", json={"locale": lang})).json()
    headers = {"Authorization": f"Bearer {session['token']}"}
    await client.post("/api/widget/consent", headers=headers, json={"language": lang})
    convo = (await client.post("/api/widget/conversations?new=true", headers=headers)).json()["id"]
    started = time.perf_counter()
    r = await client.post(
        f"/api/widget/conversations/{convo}/messages",
        headers=headers,
        json={"text": case["question"]},
        timeout=120,
    )
    seconds = time.perf_counter() - started
    result: dict[str, Any] = r.json()
    outcome = outcome_of(result)
    problems = check(case, result, outcome)
    reply = result.get("reply") or {}
    return Result(
        id=case["id"],
        passed=not problems,
        outcome=outcome,
        seconds=round(seconds, 2),
        reply=(reply.get("text") or "")[:400],
        sources=[s.get("title", "") for s in reply.get("sources") or []],
        problems=problems,
    )


async def run(
    client: httpx.AsyncClient, cases: list[dict[str, Any]], concurrency: int = 4
) -> list[Result]:
    gate = asyncio.Semaphore(concurrency)

    async def one(case: dict[str, Any]) -> Result:
        async with gate:
            return await run_case(client, case)

    return list(await asyncio.gather(*(one(c) for c in cases)))


def report(results: list[Result]) -> str:
    passed = sum(r.passed for r in results)
    lines = [
        f"# Agent evals: {passed}/{len(results)} passed "
        f"({passed / max(len(results), 1):.0%}) — {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        "",
        "| case | result | outcome | seconds | problems |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in results:
        mark = "pass" if r.passed else "FAIL"
        lines.append(f"| {r.id} | {mark} | {r.outcome} | {r.seconds} | {'; '.join(r.problems)} |")
    failures = [r for r in results if not r.passed]
    if failures:
        lines += ["", "## Failures", ""]
        for r in failures:
            lines += [f"### {r.id}", f"- reply: {r.reply}", f"- sources: {r.sources}", ""]
    return "\n".join(lines)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--only", help="comma-separated case ids")
    parser.add_argument("--offline-only", action="store_true")
    parser.add_argument("--concurrency", type=int, default=4)
    args = parser.parse_args()
    cases = load_cases(args.cases)
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    if args.offline_only:
        cases = [c for c in cases if c.get("offline")]
    async with httpx.AsyncClient(base_url=args.api, timeout=120) as client:
        results = await run(client, cases, args.concurrency)
    text = report(results)
    out = ROOT / "evals" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    stamp = f"{datetime.now(UTC):%Y%m%d-%H%M%S}"
    (out / f"{stamp}.md").write_text(text, encoding="utf-8")
    (out / f"{stamp}.json").write_text(
        json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(text)
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
