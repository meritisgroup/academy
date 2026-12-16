"""Generates traces-2w.jsonl: two weeks of Fernbrook support tickets as a trace backend would export them.

    python data/generate_traces.py        # rewrites data/traces-2w.jsonl, byte for byte the same every time

One line per `fernbrook.ticket` span (lab 3, step 1): its attributes, start, duration and a summary of its child
spans. The numbers follow what the agent did on the live API (two create calls per ticket, about 1,000 then
2,700 input tokens, 5 to 7 seconds); the outcomes are drawn at random with a fixed seed.

What is in it, so that the lab can check the learner's analysis (do not read this before you have done it):
- a baseline of escalations for every reason, slightly different per prompt version;
- a red herring: on Thursday 17 December, 11:00-16:00, the primary model is overloaded; tickets fall back to
  Haiku or are deferred, and the few Haiku tickets escalate more often;
- the incident: from Monday 21 December, 09:00, the customs team's new case references (CUS-2026-04417) appear
  in shipment notes. On prompt v2, which says "a colleague will follow up" instead of guessing, Claude quotes the
  reference and cites nothing: the grounding gate reads "-04417" as a claim and holds the reply back. Only
  tickets about a customs hold, on v2, after that hour: business accounts have more of them, which is the
  second red herring.
"""

import hashlib
import json
import random
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent
FIRST_DAY, DAYS = date(2026, 12, 14), 14
OVERLOAD = (datetime(2026, 12, 17, 11, tzinfo=timezone.utc), datetime(2026, 12, 17, 16, tzinfo=timezone.utc))
INCIDENT = datetime(2026, 12, 21, 9, tzinfo=timezone.utc)
SONNET, HAIKU = "claude-sonnet-5-5", "claude-haiku-5-5"
PRICES = {SONNET: (2.00, 10.00), HAIKU: (0.10, 0.50)}  # USD per million input / output tokens

PLANS = {"standard": 0.50, "business": 0.35, "enterprise": 0.15}
TOPICS = {  # topic: (weight per plan, knowledge base articles search_kb returns, with their weights)
    "delay": ({"standard": 30, "business": 25, "enterprise": 22}, [(["delays"], 3), (["delays", "tracking-statuses"], 2), (["delays", "customs-holds"], 1)]),
    "customs": ({"standard": 18, "business": 35, "enterprise": 15}, [(["customs-holds"], 2), (["customs-holds", "delays"], 1)]),
    "damage": ({"standard": 15, "business": 8, "enterprise": 6}, [(["damage-claims"], 1)]),
    "billing": ({"standard": 12, "business": 10, "enterprise": 15}, [(["billing"], 2), (["billing", "service-credits"], 1)]),
    "credit": ({"standard": 10, "business": 10, "enterprise": 8}, [(["service-credits"], 2), (["service-credits", "delays"], 1)]),
    "address": ({"standard": 10, "business": 4, "enterprise": 4}, [(["address-change"], 1)]),
    "cold_chain": ({"standard": 3, "business": 3, "enterprise": 28}, [(["cold-chain"], 2), (["cold-chain", "billing"], 1)]),
    "tracking": ({"standard": 8, "business": 5, "enterprise": 5}, [(["tracking-statuses"], 1)]),
}
BASELINE = {  # probability of each escalation reason, per prompt version
    "v1": {"ungrounded": 0.035, "truncated": 0.006, "turn_limit": 0.008, "refusal:unspecified": 0.004},
    "v2": {"ungrounded": 0.025, "truncated": 0.006, "turn_limit": 0.008, "refusal:unspecified": 0.004},
}
HAIKU_EXTRA = {"ungrounded": 0.06, "truncated": 0.08}  # the fallback model, on top of the baseline
INCIDENT_UNGROUNDED = 0.75


def sources_by_article() -> dict[str, list[str]]:
    """The citable chunks of each article, named as search_kb names them."""
    sources = {}
    for path in sorted((DATA / "kb").glob("*.md")):
        headings = re.findall(r"^## (.+)$", path.read_text(encoding="utf-8"), re.MULTILINE)
        anchors = [re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-") for heading in headings]
        sources[path.stem] = [f"kb/{path.stem}"] + [f"kb/{path.stem}#{anchor}" for anchor in anchors]
    return sources


def prompt_version(account_id: str, percent: int = 50) -> str:
    """The lab 2 PromptRouter at 50 %: sha256 of "<candidate>:<account>", bucket 0-99."""
    bucket = int.from_bytes(hashlib.sha256(f"v2:{account_id}".encode()).digest()[:8], "big") % 100
    return "v2" if bucket < percent else "v1"


def pick(rng: random.Random, weighted: dict | list):
    items = list(weighted.items()) if isinstance(weighted, dict) else weighted
    return rng.choices([item for item, _ in items], weights=[weight for _, weight in items])[0]


def tickets_on(day: date) -> int:
    if day == date(2026, 12, 25) or day.weekday() >= 5:
        return 16
    return 32 if day == date(2026, 12, 24) else 48


def request_id(rng: random.Random) -> str:
    return "req_011C" + "".join(rng.choices("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789", k=20))


def model_call(rng, model, input_tokens, output_tokens, stop_reason, duration_s, resends=0) -> dict:
    call = {
        "name": "anthropic.messages.create",
        "duration_ms": round(duration_s * 1000),
        "anthropic.request.id": request_id(rng),
        "gen_ai.response.model": model,
        "anthropic.message.stop_reason": stop_reason,
        "gen_ai.usage.input_tokens": input_tokens,
        "gen_ai.usage.output_tokens": output_tokens,
    }
    if resends:
        call["http.request.resend_count"] = resends
    return call


def failed_call(rng, model, duration_s, resends) -> dict:
    return {
        "name": "anthropic.messages.create",
        "duration_ms": round(duration_s * 1000),
        "anthropic.request.id": request_id(rng),
        "gen_ai.request.model": model,
        "http.response.status_code": 529,
        "error.type": "overloaded_error",
        "http.request.resend_count": resends,
    }


def tool(name: str, sources: list[str], duration_ms: int) -> dict:
    return {"name": f"execute_tool {name}", "duration_ms": duration_ms, "gen_ai.tool.name": name,
            "fernbrook.tool.is_error": False, "fernbrook.tool.sources": sources}


def ticket(rng: random.Random, number: int, start: datetime, account: tuple[str, str], chunks: dict) -> dict:
    account_id, plan = account
    version = prompt_version(account_id)
    topic = pick(rng, {name: weights[plan] for name, (weights, _) in TOPICS.items()})
    articles = pick(rng, TOPICS[topic][1])
    kb_sources = [rng.choice(chunks[article]) for article in articles]
    overloaded = OVERLOAD[0] <= start < OVERLOAD[1]

    # How the ticket ends.
    if overloaded and rng.random() < 0.2:
        status, reason, model = "deferred", "unavailable", ""
    else:
        model = HAIKU if overloaded else SONNET
        odds = dict(BASELINE[version])
        if model == HAIKU:
            odds = {reason: odds[reason] + HAIKU_EXTRA.get(reason, 0) for reason in odds}
        if topic == "customs" and version == "v2" and start >= INCIDENT:
            odds["ungrounded"] = INCIDENT_UNGROUNDED
        draw, status, reason = rng.random(), "replied", ""
        for candidate, probability in odds.items():
            if draw < probability:
                status, reason = "escalated", candidate
                break
            draw -= probability

    # The child spans, as the agent produces them.
    children, speed = [], 0.6 if model == HAIKU else 1.0
    if status == "deferred":
        children = [failed_call(rng, SONNET, rng.uniform(2.5, 5.0), 2), failed_call(rng, HAIKU, rng.uniform(2.0, 4.0), 2)]
    else:
        first_input = int(rng.gauss(990, 20))
        resends = rng.choice([1, 2]) if overloaded else 0
        children.append(model_call(rng, model, first_input, int(rng.gauss(108, 6)), "tool_use",
                                   speed * rng.lognormvariate(0.45, 0.2) + resends * rng.uniform(1.0, 3.0), resends))
        children.append(tool("lookup_customer", [f"account/{account_id}"], rng.randint(0, 2)))
        children.append(tool("search_kb", kb_sources, rng.randint(8, 25)))
        context = first_input + 108 + int(rng.gauss(1600, 120))
        if reason == "turn_limit" or rng.random() < 0.2:  # a second search before answering
            children.append(model_call(rng, model, context, int(rng.gauss(95, 8)), "tool_use", speed * rng.lognormvariate(0.5, 0.2)))
            children.append(tool("search_kb", [rng.choice(chunks[rng.choice(articles)])], rng.randint(8, 25)))
            context += 95 + int(rng.gauss(700, 80))
        if reason == "truncated":
            children.append(model_call(rng, model, context, 1024, "max_tokens", speed * rng.lognormvariate(2.0, 0.15)))
            children.append(model_call(rng, model, context, 4096, "max_tokens", speed * rng.lognormvariate(3.0, 0.15)))
        elif reason == "refusal:unspecified":
            children.append(model_call(rng, model, context, 12, "refusal", speed * rng.lognormvariate(0.2, 0.2)))
        elif reason != "turn_limit":
            children.append(model_call(rng, model, context, int(rng.gauss(330, 60)), "end_turn", speed * rng.lognormvariate(1.3, 0.25)))

    calls = [child for child in children if "gen_ai.usage.input_tokens" in child]
    input_tokens = sum(call["gen_ai.usage.input_tokens"] for call in calls)
    output_tokens = sum(call["gen_ai.usage.output_tokens"] for call in calls)
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    cited = [f"account/{account_id}", kb_sources[0]] if status == "replied" else []
    return {
        "trace_id": "%032x" % rng.getrandbits(128),
        "start": start.isoformat().replace("+00:00", "Z"),
        "duration_ms": sum(child["duration_ms"] for child in children) + rng.randint(20, 60),
        "fernbrook.ticket.id": f"T-{20000 + number}",
        "fernbrook.account.id": account_id,
        "fernbrook.account.plan": plan,
        "fernbrook.prompt.version": version,
        "fernbrook.model": model,
        "fernbrook.status": status,
        "fernbrook.reason": reason,
        "fernbrook.kb.articles": articles,
        "fernbrook.citations": cited,
        "fernbrook.llm_calls": len(calls),
        "fernbrook.usage.input_tokens": input_tokens,
        "fernbrook.usage.output_tokens": output_tokens,
        "fernbrook.usage.cache_read_input_tokens": 0,
        "fernbrook.usage.cache_creation_input_tokens": 0,
        "fernbrook.cost_usd": round((input_tokens * price_in + output_tokens * price_out) / 1_000_000, 6),
        "children": children,
    }


def generate(seed: int = 20261228) -> list[dict]:
    rng = random.Random(seed)
    accounts = [(f"ACC-{2001 + n}", pick(rng, PLANS)) for n in range(180)]
    chunks = sources_by_article()
    starts = []
    for offset in range(DAYS):
        day = FIRST_DAY + timedelta(days=offset)
        opening, closing = (8, 18) if tickets_on(day) == 16 else (7, 19)
        midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        starts += sorted(midnight + timedelta(seconds=rng.randint(opening * 3600, closing * 3600 - 1)) for _ in range(tickets_on(day)))
    return [ticket(rng, number, start, rng.choice(accounts), chunks) for number, start in enumerate(starts, 1)]


if __name__ == "__main__":
    lines = [json.dumps(trace, ensure_ascii=False, separators=(",", ":")) for trace in generate()]
    (DATA / "traces-2w.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(lines)} traces written to {DATA / 'traces-2w.jsonl'}")
