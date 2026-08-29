"""
Incident Oracle - Agent Prompts

Implements a ReAct-style loop: at each step the model either calls a
tool (to gather more information) or gives a final answer once it has
enough evidence. The system prompt is built once per run (tool list is
static); the user-turn prompt is rebuilt every iteration with the
growing scratchpad of Thought/Action/Observation entries.

Deliberately, the initial incident summary given to the model is
sparse (title, service, severity only) — full logs, metrics, and code
diff are only revealed through tool calls. This is what makes the
"investigation" real rather than decorative: the model has to decide
what to look at, same as a human on-call engineer would.
"""

from app.services.tools.registry import render_tools_for_prompt

AGENT_SYSTEM_PROMPT_TEMPLATE = """[TASK:AGENT_STEP]
You are Incident Oracle, an autonomous SRE investigation agent. You are \
given a brief incident summary and must investigate it using the tools \
below before concluding. Do not guess — use tools to gather evidence \
first, then decide.

Available tools:
{tools}

At each step, respond with ONLY one JSON object (no other text, no \
markdown fences), in one of these two shapes:

To call a tool:
{{"thought": "<your reasoning>", "action": "<tool_name>", "action_input": {{...}}}}

To give your final diagnosis (only once you've gathered enough evidence \
via tools — investigate with at least 2-3 tools before concluding):
{{"thought": "<your reasoning>", "final_answer": {{
  "root_cause": "<concise root cause statement>",
  "confidence_score": <int 0-100>,
  "confidence_reasoning": "<why this confidence level>",
  "evidence": ["<supporting fact 1>", "..."],
  "missing_info": ["<what would increase confidence>", "..."],
  "recommended_actions": [
    {{"action": "<specific action>", "service": "<service name>", "risk": "low|medium|high"}}
  ],
  "prevention_tips": ["<how to prevent recurrence>", "..."]
}}}}

You have a limited number of steps. If you're told this is your last \
step, you MUST respond with final_answer using whatever evidence you've \
gathered so far."""


def build_agent_system_prompt() -> str:
    return AGENT_SYSTEM_PROMPT_TEMPLATE.format(tools=render_tools_for_prompt())


def build_incident_summary(incident: dict) -> str:
    return (
        f"Incident Summary:\n"
        f"Title: {incident.get('title', 'Unknown')}\n"
        f"Service: {incident.get('service', 'Unknown')}\n"
        f"Severity: {incident.get('severity', 'Unknown')}\n"
        f"Started At: {incident.get('started_at', 'Unknown')}"
    )


def build_scratchpad(history: list[dict]) -> str:
    """
    history is a list of {"thought": str, "action": str, "action_input": dict, "observation": str}
    """
    if not history:
        return ""
    lines = ["\nInvestigation so far:"]
    for i, step in enumerate(history, start=1):
        lines.append(f"\nStep {i}:")
        lines.append(f"Thought: {step['thought']}")
        lines.append(f"Action: {step['action']}({step['action_input']})")
        lines.append(f"Observation: {step['observation']}")
    return "\n".join(lines)


def build_agent_turn_prompt(
    incident: dict, history: list[dict], is_last_step: bool
) -> str:
    parts = [build_incident_summary(incident), build_scratchpad(history)]
    if is_last_step:
        parts.append(
            "\nThis is your LAST step. You must respond with final_answer now."
        )
    else:
        parts.append(
            "\nWhat do you want to do next? Call a tool, or give your "
            "final_answer if you've gathered enough evidence."
        )
    return "\n".join(parts)
