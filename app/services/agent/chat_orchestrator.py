"""
Incident Oracle - Chat Agent Orchestrator

Same ReAct pattern as app/services/agent/agent_orchestrator.py, adapted
for open-ended conversation: tools operate over the whole system (not
one incident), and the final output is a plain-text reply instead of a
structured AnalysisResult.

Deliberately simpler than the incident-investigation agent: chat always
runs on the "fast" tier (no complexity scoring) since conversational
Q&A doesn't warrant the deep tier's cost, and it's capped at fewer
steps (3 vs 4) so replies stay snappy.
"""

import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging_config import get_logger
from app.services.agent.chat_prompts import build_chat_system_prompt, build_chat_turn_prompt
from app.services.json_utils import extract_json
from app.services.llm.factory import get_llm_provider
from app.services.orchestrator import OrchestrationError
from app.services.tools.chat_registry import CHAT_TOOLS

logger = get_logger(__name__)

MAX_CHAT_STEPS = 3  # up to 2 tool calls + 1 final answer


async def _run_chat_tool(tool_name: str, action_input: dict, db: AsyncSession) -> str:
    spec = CHAT_TOOLS.get(tool_name)
    if spec is None:
        return f"Error: unknown tool '{tool_name}'. Available tools: {', '.join(CHAT_TOOLS)}"

    try:
        validated_input = spec.schema.model_validate(action_input or {})
    except Exception as exc:
        return f"Error: invalid input for tool '{tool_name}': {exc}"

    try:
        return await spec.fn(db, validated_input)
    except Exception as exc:
        logger.error("chat_tool_execution_failed", tool=tool_name, error=str(exc))
        return f"Error running tool '{tool_name}': {exc}"


async def run_chat_agent(message: str, history: list[dict], db: AsyncSession) -> dict:
    """
    Run one conversational turn. `history` is prior {"role", "content"}
    messages in the conversation (NOT including `message`, which is the
    new user message being answered now).
    """
    start = time.monotonic()
    provider = get_llm_provider()
    system_prompt = build_chat_system_prompt()

    steps: list[dict] = []
    tool_calls_made: list[dict] = []
    total_cost = 0.0
    last_model_used = None
    reply: str | None = None

    for step in range(MAX_CHAT_STEPS):
        is_last_step = step == MAX_CHAT_STEPS - 1
        turn_prompt = build_chat_turn_prompt(history, message, steps, is_last_step)

        response = await provider.complete(
            prompt=turn_prompt,
            system=system_prompt,
            tier="fast",
            max_tokens=1024,
        )
        total_cost += response.estimated_cost_usd
        last_model_used = response.model_used

        try:
            data = extract_json(response.text)
        except Exception as exc:
            logger.warning("chat_step_parse_failed", step=step, error=str(exc))
            if is_last_step:
                raise OrchestrationError(
                    f"Chat agent failed to produce parseable output on final step: {exc}"
                ) from exc
            continue

        if "final_answer" in data:
            reply = str(data["final_answer"])
            break

        action = data.get("action")
        action_input = data.get("action_input", {})
        thought = data.get("thought", "")

        if not action:
            logger.warning("chat_step_missing_action", step=step, raw=data)
            continue

        observation = await _run_chat_tool(action, action_input, db)

        steps.append(
            {
                "thought": thought,
                "action": action,
                "action_input": action_input,
                "observation": observation,
            }
        )
        tool_calls_made.append({"tool": action, "input": action_input})

    if reply is None:
        raise OrchestrationError(
            f"Chat agent did not produce a final answer within {MAX_CHAT_STEPS} steps."
        )

    total_time = time.monotonic() - start

    logger.info(
        "chat_turn_complete",
        tool_calls=len(tool_calls_made),
        iterations=len(steps),
    )

    return {
        "reply": reply,
        "model_used": last_model_used,
        "tool_calls_made": tool_calls_made,
        "iterations": len(steps),
        "analysis_time_seconds": round(total_time, 3),
        "estimated_cost_usd": round(total_cost, 6),
    }
