"""
Dynamic confidence-loop research agent.

Flow:
  1. dynamic_planner()     → structured JSON plan (question_type, hypotheses, required_tasks)
  2. execute_tasks()       → runs selected executor functions against shared state
  3. evaluate_confidence() → critic scores evidence quality; decides whether to continue
  4. Loop max_iterations=2 until critic is satisfied or iterations exhausted
  5. synthesize_report()   → final structured report with confidence assessment

State dict is the central workspace, mutated in-place by each executor.
"""

import json
import re
import time

from services.gemini_client import (
    call_gemini,
    GeminiCallError,
    MissingApiKeyError,
    QuotaExceededError,
)
from services.stock_data import fetch_stock_data
from services.news import fetch_news

_SYSTEM_INSTRUCTION = """\
You are a senior equity research analyst at a hedge fund. \
You produce precise, evidence-grounded investment analysis. No filler, no speculation beyond the data given. \
When asked to output JSON, output ONLY valid JSON — no surrounding text, no markdown fences.\
"""

# The agent makes 8+ Gemini calls per run, back-to-back. The free tier allows
# ~10 req/min on gemini-2.5-flash, so a burst of calls can rate-limit the agent
# against itself. Enforce a minimum gap between calls to stay under the ceiling.
# 10 req/min == 1 call / 6s; 7s leaves headroom.
_MIN_CALL_GAP_S = 7.0
_last_call_at = 0.0


class ResearchAgentError(Exception):
    """Raised when any research agent stage fails. Message is user-safe."""


def _pace() -> None:
    """Sleep just enough to keep a minimum gap since the previous Gemini call.

    Only waits when calls arrive faster than the rate limit allows — stages that
    are naturally slow (e.g. data fetching) incur no extra delay.
    """
    global _last_call_at
    elapsed = time.monotonic() - _last_call_at
    if _last_call_at and elapsed < _MIN_CALL_GAP_S:
        time.sleep(_MIN_CALL_GAP_S - elapsed)
    _last_call_at = time.monotonic()


def _call_gemini(prompt: str, temperature: float = 0.7) -> str:
    """Thin wrapper: paces calls to respect free-tier rate limits, then delegates
    to the shared client (which handles retry + model fallback)."""
    global _last_call_at
    _pace()
    result = call_gemini(prompt, temperature=temperature, system_instruction=_SYSTEM_INSTRUCTION)
    # Re-stamp after the call returns: a slow call (retries/timeout) already
    # provided spacing, so the next _pace() measures from *now*, not call-start.
    _last_call_at = time.monotonic()
    return result


def _parse_json(text: str) -> any:
    """Extract and parse JSON from model output, tolerating markdown fences."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        for pattern in (r"\[[\s\S]*\]", r"\{[\s\S]*\}"):
            match = re.search(pattern, text)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    pass
        raise ResearchAgentError(
            f"Could not parse JSON from model output. First 300 chars: {text[:300]}"
        )


# ── Step 1: Dynamic planner ───────────────────────────────────────────────────

def dynamic_planner(question: str) -> dict:
    """
    Analyse the question and produce a structured research plan as JSON.
    The plan selects which task types to run and generates initial hypotheses.
    """
    prompt = f"""\
An institutional investor has asked: "{question}"

Classify the question and create a structured research plan.

QUESTION TYPES:
- theme_discovery:      "Who benefits from X?", "What companies gain from Y?"
- company_comparison:   "Is AAPL better than MSFT?", "Compare AMD vs NVDA"
- risk_analysis:        "What are the risks to X?", "What could hurt Y?"
- opportunity_screen:   "What sectors look attractive?", "Screen for Z characteristics"
- general_research:     Anything that does not fit the above

AVAILABLE TASK TYPES (in typical execution order):
- discover_companies:       Identify relevant public US-listed company tickers
- gather_stock_data:        Fetch financial metrics for discovered companies
- gather_news:              Fetch recent news for discovered companies
- evaluate_evidence:        Score each hypothesis against gathered data
- analyze_contradictions:   Generate counterarguments for intellectual honesty
- identify_research_gaps:   Identify missing information that limits confidence

RULES FOR SELECTING TASKS:
- Always include discover_companies as the first task (needed before any data gathering)
- Always follow discover_companies with gather_stock_data and gather_news
- For risk_analysis: emphasize analyze_contradictions and identify_research_gaps
- For theme_discovery: include all six task types
- For company_comparison: include all six task types
- For general_research: include all six task types
- Keep initial_hypotheses to 3–4 specific, testable statements
- List required_tasks in logical execution order

Output a JSON object ONLY — no text before or after:
{{
  "question_type": "theme_discovery|company_comparison|risk_analysis|opportunity_screen|general_research",
  "research_goal": "one sentence describing what this research aims to establish",
  "initial_hypotheses": [
    "specific testable hypothesis 1",
    "specific testable hypothesis 2",
    "specific testable hypothesis 3"
  ],
  "required_tasks": [
    {{"task_type": "discover_companies", "reason": "why this task is needed"}},
    {{"task_type": "gather_stock_data",  "reason": "why this task is needed"}},
    {{"task_type": "gather_news",        "reason": "why this task is needed"}}
  ],
  "success_criteria": [
    "success criterion 1",
    "success criterion 2",
    "success criterion 3"
  ]
}}"""

    return _parse_json(_call_gemini(prompt, temperature=0.4))


# ── Step 2: Task executors ────────────────────────────────────────────────────
# Each executor reads from and writes to state in-place.

def execute_discover_companies(state: dict) -> None:
    """Identify US-listed public companies for each hypothesis. Validates via yfinance."""
    hypotheses = state["hypotheses"]
    if not hypotheses:
        return

    hyp_text = "\n".join(f"{h['id']}. {h['statement']}" for h in hypotheses)

    prompt = f"""\
Hypotheses:
{hyp_text}

For each hypothesis, identify 1–2 US-listed public company tickers (NYSE / NASDAQ) most directly relevant.
Maximum 8 companies total. Prefer pure-play companies. Each ticker appears once only.

Output a JSON array only — no text before or after:
[
  {{"ticker": "NVDA", "hypothesis_id": 1, "rationale": "one sentence why this company is relevant"}},
  ...
]"""

    candidates: list[dict] = _parse_json(_call_gemini(prompt, temperature=0.5))

    validated: list[dict] = []
    seen: set[str] = set()
    for item in candidates:
        ticker = str(item.get("ticker", "")).strip().upper()
        if not ticker or ticker in seen:
            continue
        data = fetch_stock_data(ticker)
        if data is not None:
            item["ticker"] = ticker
            item["company_name"] = data.company_name or ticker
            validated.append(item)
            seen.add(ticker)

    state["companies"] = validated


def execute_gather_stock_data(state: dict) -> None:
    """Fetch financial metrics for all companies in state. No Gemini call."""
    for company in state["companies"]:
        ticker = company["ticker"]
        if ticker not in state["evidence"]:
            state["evidence"][ticker] = {
                "company_name": company.get("company_name", ticker),
                "news": [],
            }
        stock_data = fetch_stock_data(ticker)
        if stock_data:
            state["evidence"][ticker].update({
                "sector": stock_data.sector,
                "industry": stock_data.industry,
                "market_cap": stock_data.market_cap,
                "revenue": stock_data.revenue,
                "gross_margin": stock_data.gross_margin,
                "debt_to_equity": stock_data.debt_to_equity,
                "current_price": stock_data.current_price,
                "trailing_pe": stock_data.trailing_pe,
            })


def execute_gather_news(state: dict) -> None:
    """Fetch recent news for all companies in state. No Gemini call."""
    for company in state["companies"]:
        ticker = company["ticker"]
        if ticker not in state["evidence"]:
            state["evidence"][ticker] = {
                "company_name": company.get("company_name", ticker),
            }
        news_items = fetch_news(ticker, max_items=3)
        state["evidence"][ticker]["news"] = [
            {
                "title": n.title,
                "publisher": n.publisher,
                "published_at": n.published_at,
                "url": n.url,
            }
            for n in news_items
        ]


def execute_evaluate_evidence(state: dict) -> None:
    """Score each hypothesis against gathered financial evidence via Gemini."""
    hypotheses = state["hypotheses"]
    companies = state["companies"]
    evidence = state["evidence"]

    if not hypotheses or not evidence:
        return

    def _fmt(val: float | None, scale: float = 1.0, unit: str = "") -> str:
        return f"${val / scale:.1f}{unit}" if val else "N/A"

    ev_lines = []
    for ticker, ev in evidence.items():
        news_summary = "; ".join(n["title"] for n in ev.get("news", [])[:2]) or "none"
        pe = f"{ev['trailing_pe']:.1f}x" if ev.get("trailing_pe") else "N/A"
        gm = _fmt(ev.get("gross_margin"), 0.01, "%") if ev.get("gross_margin") else "N/A"
        ev_lines.append(
            f"{ticker} ({ev.get('company_name', ticker)}): "
            f"sector={ev.get('sector', '?')}, "
            f"revenue={_fmt(ev.get('revenue'), 1e9, 'B')}, "
            f"gross_margin={gm}, "
            f"market_cap={_fmt(ev.get('market_cap'), 1e9, 'B')}, "
            f"P/E={pe}. "
            f"News: {news_summary}"
        )

    company_by_hyp: dict[int, list[str]] = {}
    for c in companies:
        company_by_hyp.setdefault(c["hypothesis_id"], []).append(c["ticker"])

    hyp_text = "\n".join(
        f"{h['id']}. {h['statement']} [Companies: {', '.join(company_by_hyp.get(h['id'], ['none']))}]"
        for h in hypotheses
    )

    prompt = f"""\
Hypotheses under evaluation:
{hyp_text}

Real company evidence:
{chr(10).join(ev_lines)}

For each hypothesis, evaluate the strength of evidence from the company data above.

Output a JSON array only — no text before or after:
[
  {{
    "hypothesis_id": 1,
    "supporting_evidence": ["specific point 1", "specific point 2", "specific point 3"],
    "strength_score": 7.5,
    "confidence": "Moderate",
    "reasoning": "one sentence explanation"
  }},
  ...
]

strength_score: 1.0–10.0. confidence: Low | Moderate | High."""

    state["evaluations"] = _parse_json(_call_gemini(prompt, temperature=0.6))


def execute_analyze_contradictions(state: dict) -> None:
    """Generate counterarguments for each hypothesis."""
    hypotheses = state["hypotheses"]
    evaluations = state["evaluations"]

    if not hypotheses:
        return

    hyp_text = "\n".join(f"{h['id']}. {h['statement']}" for h in hypotheses)
    eval_text = (
        "\n".join(
            f"H{e['hypothesis_id']}: {e['strength_score']}/10 ({e['confidence']})"
            for e in evaluations
        )
        if evaluations
        else "No evaluations yet."
    )

    prompt = f"""\
Hypotheses:
{hyp_text}

Current evidence strength:
{eval_text}

For each hypothesis, generate the 3 strongest counterarguments. Ground them in economic logic, competitive dynamics, or data limitations — not speculation.

Output a JSON array only — no text before or after:
[
  {{"hypothesis_id": 1, "counterarguments": ["arg 1", "arg 2", "arg 3"]}},
  ...
]"""

    state["contradictions"] = _parse_json(_call_gemini(prompt, temperature=0.7))


def execute_identify_research_gaps(state: dict) -> None:
    """Identify the most important missing information."""
    question = state["question"]
    hypotheses = state["hypotheses"]
    evidence = state["evidence"]
    tickers = list(evidence.keys())

    if not hypotheses:
        return

    hyp_text = "\n".join(f"{h['id']}. {h['statement']}" for h in hypotheses)
    tickers_str = ", ".join(tickers) if tickers else "none"

    prompt = f"""\
Investment question: "{question}"

Hypotheses investigated:
{hyp_text}

Companies analyzed: {tickers_str}
Available data: current financials (revenue, margins, market cap, P/E) and recent news headlines only.

Identify the 4–5 most important gaps — missing information that would most improve research confidence.

Output a JSON array only — no text before or after:
[
  {{"gap": "description of missing information", "impact": "High|Medium|Low", "how_to_fill": "brief suggestion"}},
  ...
]"""

    state["gaps"] = _parse_json(_call_gemini(prompt, temperature=0.6))


# Task type → executor mapping
_TASK_EXECUTORS: dict[str, any] = {
    "discover_companies":      execute_discover_companies,
    "gather_stock_data":       execute_gather_stock_data,
    "gather_news":             execute_gather_news,
    "evaluate_evidence":       execute_evaluate_evidence,
    "analyze_contradictions":  execute_analyze_contradictions,
    "identify_research_gaps":  execute_identify_research_gaps,
}


def execute_tasks(tasks: list[dict], state: dict) -> None:
    """Execute a list of tasks in order, skipping any already completed."""
    for task in tasks:
        task_type = task.get("task_type", "")
        executor = _TASK_EXECUTORS.get(task_type)
        if executor and task_type not in state["executed_tasks"]:
            try:
                executor(state)
            except (MissingApiKeyError, QuotaExceededError):
                raise  # propagate as-is; router maps these to honest messages
            except GeminiCallError:
                stage_label = task_type.replace("_", " ").title()
                raise ResearchAgentError(
                    f"Research failed during '{stage_label}' — "
                    "the AI model was temporarily unavailable. Please try again."
                )
            state["executed_tasks"].append(task_type)


# ── Step 3: Confidence evaluator (critic) ─────────────────────────────────────

def evaluate_confidence(state: dict) -> dict:
    """
    Critic reviews research quality and decides whether more work is needed.
    Returns a dict with confidence_score, is_sufficient, recommended_next_tasks.
    """
    question = state["question"]
    question_type = state["plan"].get("question_type", "general_research")
    companies_found = len(state["companies"])
    evidence_count = len(state["evidence"])
    news_count = sum(
        1 for ev in state["evidence"].values() if ev.get("news")
    )
    evaluations_done = len(state["evaluations"])
    contradictions_done = len(state["contradictions"])
    gaps_done = len(state["gaps"])
    executed = state["executed_tasks"]
    all_possible = list(_TASK_EXECUTORS.keys())
    remaining = [t for t in all_possible if t not in executed]

    prompt = f"""\
You are a research quality critic. Evaluate whether this investment research has gathered sufficient evidence to write a reliable report.

IMPORTANT: Score evidence QUALITY and COMPLETENESS — not investment attractiveness.

Research question: "{question}"
Question type: {question_type}

Current research state:
- Companies identified: {companies_found}
- Companies with financial data: {evidence_count}
- Companies with recent news: {news_count}
- Hypotheses formed: {len(state['hypotheses'])}
- Evidence evaluations completed: {evaluations_done}
- Contradiction analyses completed: {contradictions_done}
- Research gaps identified: {gaps_done}
- Tasks already executed: {', '.join(executed) if executed else 'none'}
- Tasks not yet run: {', '.join(remaining) if remaining else 'none'}

SCORING GUIDE:
- 0–30  (low):    No companies found, or no financial data, or critical tasks skipped
- 31–64 (medium): Companies found but key analysis steps are missing
- 65–80 (high):   Good coverage; minor gaps remain
- 81–100 (high):  Comprehensive — evidence, evaluation, contradictions, and gaps all done

RULES:
- If no companies were found (companies_identified = 0), score must be ≤ 30
- If evaluate_evidence has not run and financial data exists, score must be ≤ 55
- If all tasks in "Tasks not yet run" is empty, set is_sufficient = true regardless of score
- is_sufficient = true if confidence_score ≥ 65
- recommended_next_tasks must ONLY contain tasks from "Tasks not yet run" (never suggest already-executed tasks)
- Suggest at most 3 next tasks

Output a JSON object ONLY — no text before or after:
{{
  "confidence_score": 0,
  "confidence_label": "low|medium|high",
  "is_sufficient": false,
  "reason": "one sentence explaining the score",
  "missing_evidence": ["what is missing 1", "what is missing 2"],
  "recommended_next_tasks": [
    {{"task_type": "...", "reason": "..."}}
  ]
}}"""

    return _parse_json(_call_gemini(prompt, temperature=0.4))


# ── Step 4 (final): Synthesis ─────────────────────────────────────────────────

def synthesize_report(state: dict) -> str:
    """Generate the final structured markdown report from the complete state."""
    question = state["question"]
    plan = state["plan"]
    hypotheses = state["hypotheses"]
    companies = state["companies"]
    evidence = state["evidence"]
    evaluations = state["evaluations"]
    contradictions = state["contradictions"]
    gaps = state["gaps"]
    critic_reviews = state["critic_reviews"]
    executed_tasks = state["executed_tasks"]

    hyp_map = {h["id"]: h["statement"] for h in hypotheses}
    eval_map = {e["hypothesis_id"]: e for e in evaluations}
    contra_map = {c["hypothesis_id"]: c.get("counterarguments", []) for c in contradictions}

    final_critic = critic_reviews[-1] if critic_reviews else {}
    confidence_score = final_critic.get("confidence_score", 0)
    confidence_label = final_critic.get("confidence_label", "low").capitalize()
    confidence_reason = final_critic.get("reason", "Insufficient data to assess confidence.")
    iterations_run = len(critic_reviews)

    eval_block = ""
    for e in evaluations:
        hid = e["hypothesis_id"]
        contra = contra_map.get(hid, [])
        eval_block += (
            f"\nH{hid}: {hyp_map.get(hid, '')} | Score: {e['strength_score']}/10 ({e['confidence']})\n"
            f"  Supporting: {'; '.join(e['supporting_evidence'][:2])}\n"
            f"  Counterarguments: {'; '.join(contra[:2])}\n"
        )

    company_block = ""
    for c in companies:
        ev = evidence.get(c["ticker"], {})
        mc = f"${ev['market_cap']/1e9:.0f}B" if ev.get("market_cap") else "N/A"
        gm = f"{ev['gross_margin']*100:.1f}%" if ev.get("gross_margin") else "N/A"
        score = eval_map.get(c.get("hypothesis_id", 0), {}).get("strength_score", 0)
        company_block += (
            f"- {c['ticker']} ({c.get('company_name', '')}): {c.get('rationale', '')} "
            f"| H{c.get('hypothesis_id', '?')} score: {score}/10 | MarketCap: {mc} | GrossMargin: {gm}\n"
        )

    gaps_block = "\n".join(f"- {g['gap']} (Impact: {g['impact']})" for g in gaps)
    tasks_block = " → ".join(executed_tasks) if executed_tasks else "none"
    hyp_list = "\n".join(f"{h['id']}. {h['statement']}" for h in hypotheses)

    prompt = f"""\
You are writing the final report for a dynamic investment research project.

RESEARCH QUESTION: {question}
QUESTION TYPE: {plan.get('question_type', 'general_research')}
RESEARCH GOAL: {plan.get('research_goal', '')}

TASKS EXECUTED: {tasks_block}
ITERATIONS OF CONFIDENCE REVIEW: {iterations_run}
FINAL CONFIDENCE: {confidence_score}/100 ({confidence_label}) — {confidence_reason}

HYPOTHESES:
{hyp_list}

EVIDENCE + CONTRADICTION SUMMARY:
{eval_block if eval_block else "No evaluations were completed."}

COMPANIES ANALYZED:
{company_block if company_block else "No companies were identified."}

RESEARCH GAPS:
{gaps_block if gaps_block else "No gaps were identified."}

Write the complete research report using EXACTLY this Markdown structure. Be analytical and specific. No generic filler. Total report under 1500 words.

---

# MarketMind AI Research Agent Report

## Research Question
[Restate the question exactly]

## Agent Research Path
[2–3 sentences explaining what the agent decided to investigate and why, based on the question type and tasks executed]

## Confidence Assessment

| Metric | Value |
|---|---|
| Final Confidence Score | {confidence_score}/100 |
| Confidence Label | {confidence_label} |
| Iterations Run | {iterations_run} |
| Assessment | [one sentence from the confidence_reason above] |

[If confidence is Low or Medium: add a short paragraph explaining what data was unavailable and how it limits the conclusions]

## Hypotheses Investigated
[List each hypothesis with a one-line status: Supported (score ≥7) / Partially Supported (4–6.9) / Contradicted (<4) / Not Evaluated]

## Companies / Themes Identified

| Company / Theme | Ticker | Why Relevant | Evidence Quality | Key Risk |
|---|---|---|---|---|
[one row per company — Evidence Quality: Strong / Moderate / Limited / None]

## Evidence Summary

[For each hypothesis that was evaluated: 2–3 sentences on what the evidence shows and the strength score. If no evaluations, note that explicitly.]

## Contradicting Evidence

[For each hypothesis with contradictions: 1–2 sentences on the strongest counterargument. If none, note that.]

## Research Gaps

[Bullet list of identified gaps with impact level. If none identified, note what information would typically be needed.]

## Ranked Findings

[Rank the top 3–5 companies or themes by evidence strength. For each: 2–3 sentences on why it ranked highly and 1 sentence on key risks. If confidence is Low, clearly caveat that rankings have limited reliability.]

## Final Synthesis

[5–7 sentences. Balanced, neutral conclusion. Reference specific companies and scores. Clearly state the confidence level and what it means for the conclusions. No buy/sell/hold language.]

---

Write the full report now."""

    return _call_gemini(prompt, temperature=0.7)


# ── Orchestrator ──────────────────────────────────────────────────────────────

# Human-readable labels for each pipeline step, used in streamed progress events.
_STAGE_LABELS: dict[str, str] = {
    "planner":                 "Planning Research Strategy",
    "discover_companies":      "Discovering Companies",
    "gather_stock_data":       "Gathering Financial Data",
    "gather_news":             "Gathering Recent News",
    "evaluate_evidence":       "Evaluating Evidence",
    "analyze_contradictions":  "Analyzing Contradictions",
    "identify_research_gaps":  "Identifying Research Gaps",
    "confidence_check":        "Running Confidence Check",
    "synthesize":             "Synthesizing Findings",
}

_MAX_ITERATIONS = 2


def _build_final_payload(state: dict, report: str) -> dict:
    """Assemble the complete result dict from agent state + final report."""
    return {
        "plan": state["plan"],
        "executed_tasks": state["executed_tasks"],
        "hypotheses": state["hypotheses"],
        "companies": state["companies"],
        "evaluations": state["evaluations"],
        "contradictions": state["contradictions"],
        "research_gaps": state["gaps"],
        "confidence_history": state["confidence_history"],
        "critic_reviews": state["critic_reviews"],
        "iterations_run": len(state["critic_reviews"]),
        "final_confidence": state["critic_reviews"][-1] if state["critic_reviews"] else {},
        "report": report,
    }


def _stage_result_summary(task_type: str, state: dict) -> dict:
    """A small slice of state to attach to a stage_complete event (for live UI display)."""
    if task_type == "discover_companies":
        return {"companies": [c["ticker"] for c in state["companies"]]}
    if task_type == "evaluate_evidence":
        return {
            "scores": [
                {"hypothesis_id": e.get("hypothesis_id"), "strength_score": e.get("strength_score")}
                for e in state["evaluations"]
            ]
        }
    if task_type == "identify_research_gaps":
        return {"gap_count": len(state["gaps"])}
    return {}


def run_research_agent_events(question: str):
    """
    Generator form of the agent. Yields progress event dicts as each step runs,
    and a final {"type": "complete", ...} event carrying the full result payload.

    Event types:
      {"type": "stage_start",    "task": str, "label": str}
      {"type": "stage_complete", "task": str, "label": str, "result": dict}
      {"type": "confidence",     "iteration": int, "score": int,
                                 "label": str, "is_sufficient": bool, "reason": str}
      {"type": "complete",       "result": <full payload dict>}

    Raises ResearchAgentError / MissingApiKeyError on failure; the caller decides
    whether to translate that into an HTTP error or a streamed error event.
    """

    def _guarded(stage_key: str, fn, *args):
        """Run a Gemini-backed step, converting transient failures into a clean,
        stage-specific ResearchAgentError."""
        label = _STAGE_LABELS.get(stage_key, stage_key.replace("_", " ").title())
        try:
            return fn(*args)
        except (MissingApiKeyError, QuotaExceededError):
            raise
        except GeminiCallError:
            raise ResearchAgentError(
                f"Research failed during '{label}' — "
                "the AI model was temporarily unavailable. Please try again."
            )

    # Step 1: Dynamic plan
    yield {"type": "stage_start", "task": "planner", "label": _STAGE_LABELS["planner"]}
    plan = _guarded("planner", dynamic_planner, question)
    yield {
        "type": "stage_complete",
        "task": "planner",
        "label": _STAGE_LABELS["planner"],
        "result": {
            "question_type": plan.get("question_type"),
            "planned_tasks": [t.get("task_type") for t in plan.get("required_tasks", [])],
        },
    }

    hypotheses = [
        {"id": i + 1, "statement": h, "rationale": ""}
        for i, h in enumerate(plan.get("initial_hypotheses", []))
    ]

    state: dict = {
        "question": question,
        "plan": plan,
        "hypotheses": hypotheses,
        "companies": [],
        "evidence": {},
        "evaluations": [],
        "contradictions": [],
        "gaps": [],
        "confidence_history": [],
        "critic_reviews": [],
        "executed_tasks": [],
    }

    def _run_one_task(task: dict):
        """Run a single task, emitting start/complete events. Returns events to yield."""
        task_type = task.get("task_type", "")
        executor = _TASK_EXECUTORS.get(task_type)
        if not executor or task_type in state["executed_tasks"]:
            return []
        label = _STAGE_LABELS.get(task_type, task_type.replace("_", " ").title())
        events = [{"type": "stage_start", "task": task_type, "label": label}]
        try:
            executor(state)
        except (MissingApiKeyError, QuotaExceededError):
            raise
        except GeminiCallError:
            raise ResearchAgentError(
                f"Research failed during '{label}' — "
                "the AI model was temporarily unavailable. Please try again."
            )
        state["executed_tasks"].append(task_type)
        events.append({
            "type": "stage_complete",
            "task": task_type,
            "label": label,
            "result": _stage_result_summary(task_type, state),
        })
        return events

    # Step 2: Execute planner's required tasks
    for task in plan.get("required_tasks", []):
        for event in _run_one_task(task):
            yield event

    # Step 3: Confidence loop
    for iteration in range(_MAX_ITERATIONS):
        yield {
            "type": "stage_start",
            "task": "confidence_check",
            "label": _STAGE_LABELS["confidence_check"],
        }
        critic = _guarded("confidence_check", evaluate_confidence, state)
        state["confidence_history"].append(critic.get("confidence_score", 0))
        state["critic_reviews"].append(critic)
        yield {
            "type": "confidence",
            "iteration": iteration + 1,
            "score": critic.get("confidence_score", 0),
            "label": critic.get("confidence_label", "low"),
            "is_sufficient": critic.get("is_sufficient", False),
            "reason": critic.get("reason", ""),
        }

        if critic.get("is_sufficient", False):
            break

        next_tasks = critic.get("recommended_next_tasks", [])
        if not next_tasks:
            break

        for task in next_tasks:
            for event in _run_one_task(task):
                yield event

    # Step 4: Synthesis
    yield {"type": "stage_start", "task": "synthesize", "label": _STAGE_LABELS["synthesize"]}
    report = _guarded("synthesize", synthesize_report, state)

    yield {"type": "complete", "result": _build_final_payload(state, report)}


def run_research_agent(question: str) -> dict:
    """
    Blocking orchestrator — drives the event generator to completion and returns
    only the final result payload. Kept for the non-streaming POST endpoint.

    Raises:
        ResearchAgentError / MissingApiKeyError on any stage failure.
    """
    final: dict = {}
    for event in run_research_agent_events(question):
        if event["type"] == "complete":
            final = event["result"]
    return final
