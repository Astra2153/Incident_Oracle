"""
Incident Oracle - Agent Orchestrator

The ReAct loop: think -> (call a tool | give final answer) -> observe ->
repeat, up to a step limit. This replaces the single-shot "one prompt,
one JSON response" analysis from Step 2 with genuine iterative
investigation — the model decides which tools to call and in what
order, based on what it's already learned.

Complexity scoring (from app/services/orchestrator.py) is reused
unchanged to pick which LLM tier ("fast" or "deep") the agent's
reasoning steps run on — Step 2's cost-optimization logic still applies
here, it just now governs a multi-step investigation instead of one call.
"""

import time

from app.core.config import settings
from app.core.logging_config import get_logger
from app.schemas.analysis import AnalysisResult
from app.services.agent.prompts import build_agent_system_prompt, build_agent_turn_prompt
from app.services.json_utils import extract_json
from app.services.llm.factory import get_llm_provider
from app.services.orchestrator import OrchestrationError, score_complexity
from app.services.tools.registry import TOOLS
from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

MAX_STEPS = 4  # up to 3 tool calls + 1 final answer, matching the mock's deterministic sequence


async def _run_tool(tool_name: str, action_input: dict, incident: dict, db: AsyncSession) -> str:
    spec = TOOLS.get(tool_name)
    if spec is None:
        return f"Error: unknown tool '{tool_name}'. Available tools: {', '.join(TOOLS)}"

    try:
        validated_input = spec.schema.model_validate(action_input or {})
    except Exception as exc:
        return f"Error: invalid input for tool '{tool_name}': {exc}"

    try:
        return await spec.fn(incident, db, validated_input)
    except Exception as exc:
        logger.error("tool_execution_failed", tool=tool_name, error=str(exc))
        return f"Error running tool '{tool_name}': {exc}"


async def run_agent_analysis(
    incident: dict, db: AsyncSession, use_cache: bool = True
) -> dict:
    """
    Full agentic pipeline entry point. Returns a dict combining the
    AnalysisResult fields with orchestration + agent trace metadata.
    """
    from app.services.cache import get_cached_analysis, make_cache_key, set_cached_analysis

    start = time.monotonic()
    cache_key = make_cache_key(incident)

    if use_cache:
        cached = await get_cached_analysis(cache_key)
        if cached:
            cached["from_cache"] = True
            return cached

    complexity_score, complexity_reasoning = await score_complexity(incident)
    tier = "deep" if complexity_score >= settings.COMPLEXITY_ESCALATION_THRESHOLD else "fast"

    logger.info(
        "agent_investigation_started",
        complexity_score=complexity_score,
        tier=tier,
        service=incident.get("service"),
    )

    provider = get_llm_provider()
    system_prompt = build_agent_system_prompt()

    history: list[dict] = []
    tool_calls_made: list[dict] = []
    total_cost = 0.0
    last_model_used = None
    final_result: AnalysisResult | None = None

    for step in range(MAX_STEPS):
        is_last_step = step == MAX_STEPS - 1
        turn_prompt = build_agent_turn_prompt(incident, history, is_last_step)

        response = await provider.complete(
            prompt=turn_prompt,
            system=system_prompt,
            tier=tier,
            max_tokens=1024,
        )
        total_cost += response.estimated_cost_usd
        last_model_used = response.model_used

        try:
            data = extract_json(response.text)
        except Exception as exc:
            logger.warning("agent_step_parse_failed", step=step, error=str(exc))
            if is_last_step:
                raise OrchestrationError(
                    f"Agent failed to produce parseable output on final step: {exc}"
                ) from exc
            continue

        if "final_answer" in data:
            try:
                final_result = AnalysisResult.model_validate(data["final_answer"])
            except Exception as exc:
                raise OrchestrationError(f"Agent's final_answer failed validation: {exc}") from exc
            break

        action = data.get("action")
        action_input = data.get("action_input", {})
        thought = data.get("thought", "")

        if not action:
            logger.warning("agent_step_missing_action", step=step, raw=data)
            continue

        observation = await _run_tool(action, action_input, incident, db)

        history.append(
            {
                "thought": thought,
                "action": action,
                "action_input": action_input,
                "observation": observation,
            }
        )
        tool_calls_made.append({"tool": action, "input": action_input})

    if final_result is None:
        raise OrchestrationError(
            f"Agent did not produce a final answer within {MAX_STEPS} steps."
        )

    total_time = time.monotonic() - start

    output = final_result.model_dump()
    output.update(
        {
            "model_used": last_model_used,
            "complexity_score": complexity_score,
            "complexity_reasoning": complexity_reasoning,
            "routing_tier": tier,
            "analysis_time_seconds": round(total_time, 3),
            "estimated_cost_usd": round(total_cost, 6),
            "tool_calls_made": tool_calls_made,
            "iterations": len(history),
            "from_cache": False,
        }
    )

    if use_cache:
        await set_cached_analysis(cache_key, output)

    logger.info(
        "agent_investigation_complete",
        tool_calls=len(tool_calls_made),
        confidence=output.get("confidence_score"),
        tier=tier,
    )

    return output
