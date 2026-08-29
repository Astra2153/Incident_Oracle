"""
Incident Oracle - JSON Extraction Utility

Shared by app/services/orchestrator.py and app/services/agent/ — both
need to pull a JSON object out of an LLM response that's supposed to be
pure JSON but might arrive wrapped in markdown fences anyway.
"""

import json
import re


def extract_json(text: str) -> dict:
    """
    Parse JSON out of an LLM response, tolerating markdown code fences
    that some models add even when told not to.
    """
    stripped = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", stripped, re.DOTALL)
    candidate = fence_match.group(1) if fence_match else stripped

    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        # Last resort: grab the first {...} block in the text.
        brace_match = re.search(r"\{.*\}", stripped, re.DOTALL)
        if brace_match:
            return json.loads(brace_match.group(0))
        raise
