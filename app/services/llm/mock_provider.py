"""
Incident Oracle - Mock LLM Provider

Zero cost, zero API calls, zero external dependencies. Used while
LLM_PROVIDER=mock in settings (the default). It pattern-matches on
keywords in the incident text to return a plausible, varied analysis —
enough to fully exercise the orchestrator, routing, caching, and API
layers before spending a cent on real Claude calls.

Swap to the real thing later by setting LLM_PROVIDER=anthropic — nothing
else in the codebase needs to change.
"""

import asyncio
import json
import random
import re
import time

from app.services.llm.base import LLMProvider, LLMResponse, Tier

# Each scenario: (keywords to match in the prompt, canned analysis dict)
_SCENARIOS: list[tuple[list[str], dict]] = [
    (
        ["timeout", "connection pool", "connection refused"],
        {
            "root_cause": (
                "Database connection pool exhaustion caused new requests to "
                "queue and eventually time out under peak load."
            ),
            "confidence_score": 87,
            "confidence_reasoning": (
                "Error logs show a consistent spike in 'connection pool "
                "exhausted' messages correlated exactly with the latency "
                "spike in the metrics."
            ),
            "evidence": [
                "Connection pool exhaustion errors began 2 minutes before the first customer-facing timeout",
                "Active connections metric hit the configured pool ceiling (100/100) and stayed pinned there",
                "No corresponding increase in query duration, ruling out a slow-query root cause",
            ],
            "missing_info": [
                "Confirmation of whether pool size was recently changed in config",
                "Downstream service dependency health during the same window",
            ],
            "recommended_actions": [
                {"action": "Increase database connection pool size from 100 to 250", "service": "payment-api", "risk": "low"},
                {"action": "Add connection pool utilization alerting at 80% threshold", "service": "payment-api", "risk": "low"},
                {"action": "Audit for connection leaks in recent request-handling code", "service": "payment-api", "risk": "medium"},
            ],
            "prevention_tips": [
                "Set up proactive alerting before pools reach saturation, not after",
                "Load test connection pool limits before high-traffic events",
            ],
        },
    ),
    (
        ["memory leak", "oom", "out of memory", "memory usage"],
        {
            "root_cause": (
                "A memory leak introduced in the latest deploy causes heap "
                "usage to grow unbounded until the process is OOM-killed."
            ),
            "confidence_score": 78,
            "confidence_reasoning": (
                "Memory usage graph shows a steady linear climb starting "
                "exactly at the deploy timestamp, a classic leak signature, "
                "though the exact leaking object wasn't directly observed."
            ),
            "evidence": [
                "Heap memory grew linearly from 40% to 95% over 3 hours post-deploy",
                "Deploy diff added a new caching layer with no eviction policy",
                "OOM-kill events in container logs align with memory ceiling breaches",
            ],
            "missing_info": [
                "Heap dump/profiler output to confirm which object is leaking",
                "Whether the new cache has any TTL or max-size configuration",
            ],
            "recommended_actions": [
                {"action": "Roll back the latest deploy to the previous stable version", "service": "checkout-service", "risk": "low"},
                {"action": "Add a max-size and TTL eviction policy to the new cache layer", "service": "checkout-service", "risk": "medium"},
                {"action": "Capture a heap profile in staging under load before re-deploying", "service": "checkout-service", "risk": "low"},
            ],
            "prevention_tips": [
                "Require memory-usage regression checks in CI before merging caching changes",
                "Set container memory alerts at 70% to catch leaks before they cause outages",
            ],
        },
    ),
    (
        ["replica lag", "stale read", "read replica"],
        {
            "root_cause": (
                "Read replica lag exceeded acceptable bounds, causing "
                "clients to read stale data immediately after writes."
            ),
            "confidence_score": 82,
            "confidence_reasoning": (
                "Replica lag metric spiked to 45 seconds during the incident "
                "window, well above the 2-second SLA, directly matching "
                "customer reports of 'my order disappeared'."
            ),
            "evidence": [
                "Replica lag jumped from 0.5s to 45s starting at incident start time",
                "A large batch job began writing to the primary at the same timestamp",
                "Affected requests all used the read-replica connection string",
            ],
            "missing_info": [
                "Whether the batch job is expected to run during peak hours",
                "Current replica hardware/IOPS provisioning vs. write volume",
            ],
            "recommended_actions": [
                {"action": "Route the batch job to run during off-peak hours", "service": "orders-db", "risk": "low"},
                {"action": "Add read-after-write consistency for order confirmation flows", "service": "orders-api", "risk": "medium"},
                {"action": "Scale up replica IOPS provisioning", "service": "orders-db", "risk": "low"},
            ],
            "prevention_tips": [
                "Alert when replica lag exceeds 5 seconds, well before user impact",
                "Use read-after-write consistency for any flow immediately following a write",
            ],
        },
    ),
    (
        ["rate limit", "429", "throttl"],
        {
            "root_cause": (
                "An upstream third-party API began rate-limiting requests "
                "after a traffic pattern change, causing cascading failures "
                "in dependent services."
            ),
            "confidence_score": 91,
            "confidence_reasoning": (
                "429 responses from the third-party provider directly "
                "precede every downstream error in the trace logs, with no "
                "other anomalies present."
            ),
            "evidence": [
                "Third-party API returned 429 status codes starting 12:03 UTC",
                "Retry storm from the client amplified the original rate-limit breach",
                "No code deploy occurred in the affected service in the prior 24 hours",
            ],
            "missing_info": [
                "Whether the third party changed their rate limits without notice",
                "Current request volume vs. contracted rate limit tier",
            ],
            "recommended_actions": [
                {"action": "Implement exponential backoff with jitter on retries", "service": "notifications-service", "risk": "low"},
                {"action": "Add a circuit breaker around the third-party integration", "service": "notifications-service", "risk": "medium"},
                {"action": "Contact vendor to confirm/raise the rate limit tier", "service": "notifications-service", "risk": "low"},
            ],
            "prevention_tips": [
                "Never retry without backoff against a rate-limited dependency",
                "Track third-party rate-limit headroom as a first-class metric",
            ],
        },
    ),
]

_GENERIC_FALLBACK = {
    "root_cause": (
        "The available signals point to a service-level failure, but the "
        "provided data doesn't clearly isolate a single root cause."
    ),
    "confidence_score": 52,
    "confidence_reasoning": (
        "No strong correlating signal (deploy, resource exhaustion, or "
        "dependency failure) stood out clearly in the provided logs."
    ),
    "evidence": [
        "Error rate increased above baseline during the reported window",
        "No single service or dependency shows an obviously anomalous pattern",
    ],
    "missing_info": [
        "Full request traces spanning the incident window",
        "Recent deploy history across all potentially affected services",
        "Infrastructure-level metrics (CPU, network, disk I/O)",
    ],
    "recommended_actions": [
        {"action": "Pull full distributed traces for the incident window", "service": "unknown", "risk": "low"},
        {"action": "Check deploy history across all upstream/downstream services", "service": "unknown", "risk": "low"},
    ],
    "prevention_tips": [
        "Ensure comprehensive tracing is enabled across all services for faster diagnosis next time",
    ],
}


def _pick_scenario(text: str) -> dict:
    text_lower = text.lower()
    for keywords, scenario in _SCENARIOS:
        if any(kw in text_lower for kw in keywords):
            return scenario
    return _GENERIC_FALLBACK


def _estimate_complexity(text: str) -> int:
    """Heuristic complexity score so mock routing behaves realistically."""
    text_lower = text.lower()
    score = 3
    high_signals = [
        "cascading", "multiple services", "data loss", "security",
        "has code diff: yes", "recent deploy", "corruption", "breach",
    ]
    medium_signals = ["timeout", "memory", "replica", "rate limit", "429"]
    score += sum(2 for s in high_signals if s in text_lower)
    score += sum(1 for s in medium_signals if s in text_lower)
    return max(1, min(10, score))


def _extract_incident_title(text: str) -> str:
    match = re.search(r"^Title:\s*(.+)$", text, re.MULTILINE)
    return match.group(1).strip() if match else "this incident"


def _strip_kb_search_observation(text: str) -> str:
    """
    kb_search returns reference material from a general knowledge base —
    it can legitimately mention terms from *other* incident types (e.g. a
    weak third-place match on "OOM" for an incident that's actually about
    replica lag). That's fine for a real reasoning model, which can judge
    relevance, but it actively confuses this mock's naive keyword-priority
    matching. So the mock's own scenario-picking heuristic deliberately
    ignores kb_search's observation text and only looks at the incident's
    own data (title/service/severity plus fetch_logs/fetch_metrics/
    fetch_code_diff observations) — the same scope a human would trust
    first when a retrieved reference and direct evidence disagree.
    """
    return re.sub(
        r"Action: kb_search\([^)]*\)\nObservation:.*?(?=\n\nStep|\Z)",
        "",
        text,
        flags=re.DOTALL,
    )


def _next_agent_step(prompt: str) -> dict:
    """
    Deterministic ReAct policy for the mock provider: investigate with
    fetch_logs -> fetch_metrics -> kb_search, then conclude. This gives
    a realistic, demoable multi-step trace without needing a real LLM
    to decide tool order.

    Once fetch_logs' observation (containing the real error_logs text)
    has been appended to the scratchpad, _pick_scenario(prompt) — run at
    the final step — naturally finds the right keywords, since the
    scratchpad is part of `prompt` by then.
    """
    observation_count = prompt.count("Observation:")

    if observation_count == 0:
        return {
            "thought": "I don't have enough information yet. Let me check the error logs first.",
            "action": "fetch_logs",
            "action_input": {"source": "error_logs"},
        }
    if observation_count == 1:
        return {
            "thought": "The logs give me a lead. Let me check the metrics to confirm the pattern.",
            "action": "fetch_metrics",
            "action_input": {},
        }
    if observation_count == 2:
        title = _extract_incident_title(prompt)
        return {
            "thought": "I have a working hypothesis. Let me check if this matches a known pattern.",
            "action": "kb_search",
            "action_input": {"query": title},
        }

    scenario = _pick_scenario(_strip_kb_search_observation(prompt))
    return {
        "thought": (
            "I've gathered logs, metrics, and a matching knowledge base "
            "pattern. I have enough evidence to conclude."
        ),
        "final_answer": scenario,
    }


def _extract_user_message(text: str) -> str:
    match = re.search(r"^New user message:\s*(.+)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _extract_last_observation(text: str) -> str:
    parts = text.split("Observation:")
    if len(parts) > 1:
        return parts[-1].strip()
    return ""


def _next_chat_step(prompt: str) -> dict:
    """
    Deterministic mock policy for the chat agent: pick a tool based on
    simple keyword matching in the user's message, then synthesize a
    reply from whatever the tool returned. Real providers (Anthropic)
    ignore this entirely and reason for themselves.
    """
    observation_count = prompt.count("Observation:")
    message = _extract_user_message(prompt)
    msg_lower = message.lower()

    if observation_count == 0:
        if len(msg_lower) < 30 and any(
            g in msg_lower for g in ["hello", "hi ", "hey", "thanks", "thank you"]
        ):
            return {
                "thought": "This is a greeting, no tool needed.",
                "final_answer": (
                    "Hi! I'm the Incident Oracle assistant. Ask me about past "
                    "incidents, system health stats, or how to fix common "
                    "problems like connection pool exhaustion or memory leaks."
                ),
            }
        if any(kw in msg_lower for kw in ["how many", "stats", "overview", "total incident", "average confidence"]):
            return {
                "thought": "This asks for aggregate stats.",
                "action": "get_incident_stats",
                "action_input": {},
            }
        if any(kw in msg_lower for kw in ["how do", "how to", "fix", "prevent", "cause of", "best practice"]):
            return {
                "thought": "This is a general knowledge question, searching the knowledge base.",
                "action": "kb_search",
                "action_input": {"query": message},
            }
        severity = "any"
        for level in ("critical", "warning", "info"):
            if level in msg_lower:
                severity = level
                break
        return {
            "thought": "This asks about specific incidents, searching incident history.",
            "action": "search_incidents",
            "action_input": {"query": "", "severity": severity, "limit": 5},
        }

    observation = _extract_last_observation(prompt)
    return {
        "thought": "I have enough information to answer now.",
        "final_answer": f"Here's what I found:\n\n{observation}",
    }


class MockLLMProvider(LLMProvider):
    """Free, local, deterministic-ish stand-in for a real LLM."""

    async def complete(
        self,
        prompt: str,
        system: str = "",
        tier: Tier = "fast",
        max_tokens: int = 2048,
    ) -> LLMResponse:
        start = time.monotonic()

        # Simulate realistic latency: fast tier is quicker than deep tier.
        simulated_delay = random.uniform(0.3, 0.8) if tier == "fast" else random.uniform(1.0, 2.2)
        await asyncio.sleep(simulated_delay)

        is_complexity_task = "[TASK:COMPLEXITY_SCORING]" in system
        is_agent_task = "[TASK:AGENT_STEP]" in system
        is_chat_task = "[TASK:CHAT_AGENT]" in system

        # IMPORTANT: only scan `prompt` (the actual incident data), never
        # `system` — the system prompts describe scoring criteria using
        # words like "cascading" and "security", which would otherwise
        # falsely trigger on every request regardless of real content.
        if is_complexity_task:
            score = _estimate_complexity(prompt)
            payload = {
                "complexity_score": score,
                "reasoning": (
                    f"Mock triage detected {'high' if score >= 6 else 'low'}-complexity "
                    "signals in the incident description."
                ),
            }
        elif is_chat_task:
            payload = _next_chat_step(prompt)
        elif is_agent_task:
            payload = _next_agent_step(prompt)
        else:
            payload = _pick_scenario(prompt)

        text = json.dumps(payload)
        latency = time.monotonic() - start

        # Rough token estimate: ~4 chars per token, for realistic-looking cost display.
        input_tokens = max(1, (len(system) + len(prompt)) // 4)
        output_tokens = max(1, len(text) // 4)

        return LLMResponse(
            text=text,
            model_used=f"mock-{tier}",
            tier=tier,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_seconds=latency,
            estimated_cost_usd=0.0,
        )