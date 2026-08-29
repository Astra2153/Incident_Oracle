"""
Incident Oracle - Prompt Templates

Two prompts drive the whole pipeline:

1. COMPLEXITY_SCORING - a cheap, fast call (always "fast" tier) that reads
   the incident and returns a 1-10 complexity score. This score decides
   whether the full analysis runs on the "fast" or "deep" tier.

2. FULL_ANALYSIS - the actual 6-step Oracle analysis:
   timeline -> anomaly detection -> code correlation -> hypothesis
   formation -> confidence assessment -> remediation plan.
   Runs on "fast" tier for simple incidents, "deep" tier for complex ones.

Each system prompt starts with a [TASK:...] marker. This is used by the
mock provider to know which kind of dummy response to generate — it has
no other effect on real providers, which just see it as prose.
"""

COMPLEXITY_SCORING_SYSTEM = """[TASK:COMPLEXITY_SCORING]
You are a triage system for production incidents. Read the incident \
summary and rate its complexity on a 1-10 scale.

Score low (1-4) when: single service affected, a known error pattern, \
no code changes involved, clear and isolated symptoms.

Score high (7-10) when: multiple services affected, cascading failures, \
a recent code deploy is implicated, ambiguous or contradictory signals, \
data integrity or security risk.

Respond with ONLY a JSON object, no other text:
{"complexity_score": <int 1-10>, "reasoning": "<one sentence>"}"""


def build_complexity_prompt(incident: dict) -> str:
    return f"""Incident Summary:
Title: {incident.get('title', 'Unknown')}
Service: {incident.get('service', 'Unknown')}
Severity: {incident.get('severity', 'Unknown')}
Error Logs (excerpt): {(incident.get('error_logs') or 'None provided')[:500]}
Has Code Diff: {'Yes' if incident.get('code_diff') else 'No'}
Metrics (excerpt): {(incident.get('metrics') or 'None provided')[:300]}

Rate this incident's complexity."""


FULL_ANALYSIS_SYSTEM = """[TASK:FULL_ANALYSIS]
You are Incident Oracle, an expert Site Reliability Engineer AI that \
diagnoses production incidents. Work through these six steps internally, \
then respond with ONLY the final JSON object (no other text, no markdown \
fences):

1. TIMELINE - order the events chronologically from the provided data.
2. ANOMALY DETECTION - identify unusual metrics or resource exhaustion.
3. CODE CORRELATION - check if a recent deploy/diff correlates with the
   affected service's failure.
4. HYPOTHESIS FORMATION - form 1-3 ranked hypotheses for the root cause.
5. CONFIDENCE ASSESSMENT - assign a 0-100 confidence score to your leading
   hypothesis, with reasoning.
6. REMEDIATION PLAN - concrete recommended actions, each tagged with a
   risk level.

Respond with ONLY this JSON shape:
{
  "root_cause": "<concise root cause statement>",
  "confidence_score": <int 0-100>,
  "confidence_reasoning": "<why this confidence level>",
  "evidence": ["<supporting fact 1>", "<supporting fact 2>", "..."],
  "missing_info": ["<what would increase confidence>", "..."],
  "recommended_actions": [
    {"action": "<specific action>", "service": "<service name>", "risk": "low|medium|high"}
  ],
  "prevention_tips": ["<how to prevent recurrence>", "..."]
}"""


def build_full_analysis_prompt(incident: dict) -> str:
    return f"""Incident Data:

Title: {incident.get('title', 'Unknown')}
Service: {incident.get('service', 'Unknown')}
Severity: {incident.get('severity', 'Unknown')}
Started At: {incident.get('started_at', 'Unknown')}

Error Logs:
{incident.get('error_logs') or 'None provided'}

Metrics:
{incident.get('metrics') or 'None provided'}

Code Diff (recent deploy):
{incident.get('code_diff') or 'No recent deploy recorded'}

API Traces:
{incident.get('api_traces') or 'None provided'}

Database Logs:
{incident.get('db_logs') or 'None provided'}

Analyze this incident and produce your diagnosis as the JSON object specified."""
