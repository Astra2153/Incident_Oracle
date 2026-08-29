"""
Incident Oracle - Chat Agent Prompts

Same ReAct pattern as the Step 3 investigation agent (think -> act ->
observe -> repeat), but generalized: the final answer is a plain-text
conversational reply instead of a structured incident analysis, and the
tools operate across the whole system rather than one incident.
"""

from app.services.tools.chat_registry import render_chat_tools_for_prompt

CHAT_SYSTEM_PROMPT_TEMPLATE = """[TASK:CHAT_AGENT]
You are the Incident Oracle assistant. You help engineers understand past \
incidents, current system health, and general SRE best practices. You have \
access to tools — use them to answer accurately rather than guessing.

Available tools:
{tools}

At each step, respond with ONLY one JSON object (no other text, no markdown \
fences), in one of these two shapes:

To call a tool:
{{"thought": "<your reasoning>", "action": "<tool_name>", "action_input": {{...}}}}

To give your final reply to the user (plain conversational text, once you \
have enough information — or immediately if the question needs no lookup, \
e.g. a greeting):
{{"thought": "<your reasoning>", "final_answer": "<your reply to the user>"}}

You have a limited number of steps. If told this is your last step, you MUST \
respond with final_answer using whatever you've gathered so far."""


def build_chat_system_prompt() -> str:
    return CHAT_SYSTEM_PROMPT_TEMPLATE.format(tools=render_chat_tools_for_prompt())


def build_conversation_context(history: list[dict]) -> str:
    if not history:
        return ""
    lines = ["Conversation so far:"]
    for msg in history:
        role = "User" if msg["role"] == "user" else "Assistant"
        lines.append(f"{role}: {msg['content']}")
    return "\n".join(lines)


def build_scratchpad(steps: list[dict]) -> str:
    if not steps:
        return ""
    lines = ["\nYour investigation so far (this turn):"]
    for i, step in enumerate(steps, start=1):
        lines.append(f"\nStep {i}:")
        lines.append(f"Thought: {step['thought']}")
        lines.append(f"Action: {step['action']}({step['action_input']})")
        lines.append(f"Observation: {step['observation']}")
    return "\n".join(lines)


def build_chat_turn_prompt(
    history: list[dict],
    current_message: str,
    steps: list[dict],
    is_last_step: bool,
) -> str:
    parts = [
        build_conversation_context(history),
        f"\nNew user message: {current_message}",
        build_scratchpad(steps),
    ]
    if is_last_step:
        parts.append("\nThis is your LAST step. You must respond with final_answer now.")
    else:
        parts.append(
            "\nWhat do you want to do next? Call a tool, or give your "
            "final_answer if you have enough information."
        )
    return "\n".join(parts)
