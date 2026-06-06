from services.gemini_client import call_gemini, GeminiCallError, MissingApiKeyError

_SYSTEM_INSTRUCTION = """\
You are a senior equity research analyst at a hedge fund. Your job is to write concise, \
structured investment memos that help portfolio managers make informed decisions.

Non-negotiable rules:
- Use ONLY the data, descriptions, and news headlines provided in the prompt. Zero outside knowledge.
- Never invent, estimate, or infer a metric or news event not explicitly in the input.
- If a field is missing, write "Unavailable" and continue — do not approximate.
- Do not say "buy", "sell", or "hold". Use neutral language: "appears attractive", \
"appears expensive", "risk profile is elevated", "worth monitoring".
- No generic filler. Every sentence must be grounded in the data given.
- Output clean Markdown only. No extra commentary outside the memo structure.\
"""


# ── Formatting helpers ────────────────────────────────────────────────────────

def _fmt_currency(value: float | None, scale: float = 1.0, unit: str = "") -> str:
    if value is None:
        return "Unavailable"
    return f"${value / scale:,.2f}{unit}"


def _fmt_float(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "Unavailable"
    return f"{value:,.2f}{suffix}"


def _fmt_percent(value: float | None) -> str:
    if value is None:
        return "Unavailable"
    return f"{value * 100:.1f}%"


def _week_range(data: dict) -> str:
    high = data.get("week_52_high")
    low = data.get("week_52_low")
    if high is not None and low is not None:
        return f"{_fmt_currency(low)} – {_fmt_currency(high)}"
    return "Unavailable"


# ── Table builders ────────────────────────────────────────────────────────────

def _build_snapshot_table(stock_data: dict) -> str:
    rows = [
        ("Company",       stock_data.get("company_name") or "Unavailable"),
        ("Sector",        stock_data.get("sector") or "Unavailable"),
        ("Industry",      stock_data.get("industry") or "Unavailable"),
        ("Current Price", _fmt_currency(stock_data.get("current_price"))),
        ("Market Cap",    _fmt_currency(stock_data.get("market_cap"), 1e9, "B")),
        ("P/E Ratio",     _fmt_float(stock_data.get("trailing_pe"))),
        ("EPS (TTM)",     _fmt_currency(stock_data.get("eps"))),
        ("Revenue (TTM)", _fmt_currency(stock_data.get("revenue"), 1e9, "B")),
        ("Gross Margin",  _fmt_percent(stock_data.get("gross_margin"))),
        ("Debt/Equity",   _fmt_float(stock_data.get("debt_to_equity"))),
        ("52-Week Range", _week_range(stock_data)),
    ]
    lines = ["| Metric | Value |", "|---|---|"]
    for metric, value in rows:
        lines.append(f"| {metric} | {value} |")
    return "\n".join(lines)


def _build_comparison_table(stock_data: dict, peer_data: dict) -> str:
    t = stock_data.get("ticker", "Ticker 1")
    p = peer_data.get("ticker", "Ticker 2")
    rows = [
        ("Company",       stock_data.get("company_name") or "Unavailable",      peer_data.get("company_name") or "Unavailable"),
        ("Sector",        stock_data.get("sector") or "Unavailable",             peer_data.get("sector") or "Unavailable"),
        ("Industry",      stock_data.get("industry") or "Unavailable",           peer_data.get("industry") or "Unavailable"),
        ("Current Price", _fmt_currency(stock_data.get("current_price")),        _fmt_currency(peer_data.get("current_price"))),
        ("Market Cap",    _fmt_currency(stock_data.get("market_cap"), 1e9, "B"), _fmt_currency(peer_data.get("market_cap"), 1e9, "B")),
        ("P/E Ratio",     _fmt_float(stock_data.get("trailing_pe")),             _fmt_float(peer_data.get("trailing_pe"))),
        ("EPS (TTM)",     _fmt_currency(stock_data.get("eps")),                  _fmt_currency(peer_data.get("eps"))),
        ("Revenue (TTM)", _fmt_currency(stock_data.get("revenue"), 1e9, "B"),    _fmt_currency(peer_data.get("revenue"), 1e9, "B")),
        ("Gross Margin",  _fmt_percent(stock_data.get("gross_margin")),          _fmt_percent(peer_data.get("gross_margin"))),
        ("Debt/Equity",   _fmt_float(stock_data.get("debt_to_equity")),          _fmt_float(peer_data.get("debt_to_equity"))),
        ("52-Week Range", _week_range(stock_data),                               _week_range(peer_data)),
    ]
    lines = [f"| Metric | {t} | {p} |", "|---|---|---|"]
    for metric, v1, v2 in rows:
        lines.append(f"| {metric} | {v1} | {v2} |")
    return "\n".join(lines)


# ── News formatter ────────────────────────────────────────────────────────────

def _format_news_block(ticker: str, news_items: list) -> str:
    if not news_items:
        return (
            f"--- RECENT NEWS: {ticker} ---\n"
            f"No recent news available from data source.\n"
            f"--- END NEWS: {ticker} ---"
        )
    lines = [f"--- RECENT NEWS: {ticker} ---"]
    for i, item in enumerate(news_items, 1):
        link = f" | URL: {item.url}" if item.url else ""
        lines.append(f'{i}. "{item.title}" — {item.publisher}, {item.published_at}{link}')
    lines.append(f"--- END NEWS: {ticker} ---")
    return "\n".join(lines)


# ── Prompt builders ───────────────────────────────────────────────────────────

def _data_preamble(ticker: str, company: str, description: str, snapshot_table: str) -> str:
    return f"""\
Use ONLY the business description, data table, and news headlines below. Do not draw on outside knowledge.

--- BUSINESS DESCRIPTION ---
{description}
--- END DESCRIPTION ---

--- DATA TABLE (copy this verbatim into the Company Snapshot section — do not change any value) ---
{snapshot_table}
--- END DATA TABLE ---"""


def _comparison_preamble(
    ticker: str, company: str, description: str,
    peer: str, peer_company: str, peer_description: str,
    comparison_table: str,
) -> str:
    return f"""\
Use ONLY the business descriptions, data table, and news headlines below. Do not draw on outside knowledge.

--- COMPANY 1: {ticker} ({company}) ---
{description}
--- END COMPANY 1 DESCRIPTION ---

--- COMPANY 2: {peer} ({peer_company}) ---
{peer_description}
--- END COMPANY 2 DESCRIPTION ---

--- COMPARISON TABLE (copy this verbatim into Section 2 — do not change any value) ---
{comparison_table}
--- END COMPARISON TABLE ---"""


def _risk_manager_section() -> str:
    return """\
## 9. Risk Manager View
Write from the perspective of a risk manager at an investment firm — not a stock picker. \
The goal is portfolio protection and risk sizing, not upside capture. \
Write exactly 4 bullet points, one for each dimension below. \
Each bullet must be 1–3 sentences grounded strictly in the provided data. \
If the data is insufficient to assess a dimension, state that explicitly.

- **Valuation Risk:** Assess whether the current P/E, price relative to the 52-week range, \
and market cap suggest the stock is priced for perfection, fairly valued, or at a discount. \
State the valuation risk level: Low, Moderate, or Elevated.
- **Financial Risk:** Assess balance sheet health using the debt/equity ratio and gross margin. \
Is the company financially resilient or vulnerable to a downturn? \
State the financial risk level: Low, Moderate, or Elevated.
- **Business Concentration Risk:** Based on the sector, industry, and business description, \
assess whether the company has meaningful revenue or business model concentration. \
State the concentration risk level: Low, Moderate, or Elevated.
- **Market/Macro Risk:** Based on the industry and business model described, \
identify the key macro or market conditions that could adversely affect this company. \
State the macro risk level: Low, Moderate, or Elevated."""


def _recent_developments_section() -> str:
    return """\
## 3. Recent Developments
Using ONLY the headlines provided in the RECENT NEWS data block above, write 3–5 bullet points. \
For each item: state the headline and explain in one sentence why it may matter for investors. \
Where a URL was provided, format the headline as a Markdown link: [Headline](URL). \
Do not invent context, embellish, or draw on knowledge not in the provided headlines. \
Do not overstate the impact of any single headline. \
If no news was provided, write exactly: "Recent news was unavailable from the data source." """


def _recent_developments_comparison_section(ticker: str, peer: str) -> str:
    return f"""\
## 3. Recent Developments Comparison
Using ONLY the headlines provided in the RECENT NEWS data blocks above, \
create a Markdown table with columns: Company, Recent Development, Why It Matters. \
Include up to 5 rows total across both companies, prioritizing the most investment-relevant headlines. \
Where a URL was provided, format the headline as a Markdown link: [Headline](URL). \
Do not invent context or embellish. Keep each cell concise.

| Company | Recent Development | Why It Matters |
|---|---|---|

If no news is available for {ticker}, note that in the table. \
If no news is available for {peer}, note that in the table."""


def _standard_sections(ticker: str) -> str:
    return f"""\
# MarketMind AI Equity Memo: {ticker}

## 1. Executive Summary
Write exactly 3 concise bullet points summarizing the investment situation. \
Be analytical — each bullet should deliver an insight, not just restate a fact. \
The third bullet must explicitly state the overall risk profile as **Low**, **Moderate**, or **Elevated** \
with a one-sentence justification grounded in the data.

## 2. Company Snapshot
[PASTE THE DATA TABLE EXACTLY AS PROVIDED ABOVE. DO NOT MODIFY ANY VALUE.]

{_recent_developments_section()}

## 4. Investment Thesis
Write 2–3 short paragraphs covering:
- What the data suggests could make the stock attractive to investors
- What the market may already be pricing in (reference valuation multiples if available)
- What an investor should pay attention to next

## 5. Bull Case
Write exactly 3 bullet points. Each must be a specific, data-grounded reason the stock could outperform.

## 6. Bear Case
Write exactly 3 bullet points. Each must be a specific, data-grounded concern that could weigh on performance.

## 7. Key Risks
Write exactly 3 bullet points identifying the most significant risks derivable from the data. \
Do not repeat points already made in the Bear Case — focus on tail risks and structural concerns.

## 8. Analyst Takeaway
Write 4–6 sentences giving a balanced, neutral final view. \
Reference specific metrics. Use language like "appears attractive at current levels", \
"risk profile is elevated", or "worth monitoring". \
Do not give direct financial advice. Do not say "buy", "sell", or "hold".

{_risk_manager_section()}"""


def _comparison_sections(ticker: str, peer: str) -> str:
    return f"""\
# MarketMind AI Comparable Company Memo: {ticker} vs {peer}

## 1. Executive Summary
Write exactly 3 concise bullet points comparing the two companies. \
Each bullet must deliver an analytical insight grounded in the data — not just restate facts. \
One bullet must identify which company appears stronger on valuation, growth, or financial health. \
One bullet must state a comparative overall risk profile: Low, Moderate, or Elevated, and for which company.

## 2. Company Comparison Snapshot
[PASTE THE COMPARISON TABLE EXACTLY AS PROVIDED ABOVE. DO NOT MODIFY ANY VALUE.]

{_recent_developments_comparison_section(ticker, peer)}

## 4. Relative Investment Thesis
Write 2–3 short paragraphs:
- Where {ticker} appears to have a data-supported advantage
- Where {peer} appears to have a data-supported advantage
- What investors should monitor before forming a view on either company

## 5. Bull Case for {ticker}
Write exactly 3 bullet points. Each must be a specific, data-grounded reason {ticker} could outperform.

## 6. Bull Case for {peer}
Write exactly 3 bullet points. Each must be a specific, data-grounded reason {peer} could outperform.

## 7. Risk Manager View
Write from the perspective of a risk manager comparing both companies for portfolio sizing. \
Write exactly 4 bullet points, one per dimension. Each must compare both companies and state which carries higher risk.

- **Valuation Risk:** Compare P/E ratios, price vs 52-week range, and market caps. \
Which appears more expensively priced? State which has higher valuation risk.
- **Financial Risk:** Compare gross margins and debt/equity ratios. \
Which has a stronger balance sheet? State which has higher financial risk.
- **Business Concentration Risk:** Compare sector, industry, and business model concentration. \
Which has higher revenue or model concentration risk? State the relative risk.
- **Market/Macro Risk:** Compare macro exposure based on industries and business models. \
State which has higher macro risk.

## 8. Key Risks

**{ticker} — Key Risks:**
Write exactly 3 bullet points identifying the most significant risks for {ticker} derivable from the data.

**{peer} — Key Risks:**
Write exactly 3 bullet points identifying the most significant risks for {peer} derivable from the data.

## 9. Analyst Takeaway
Write 4–6 sentences giving a balanced, neutral comparison of both companies. \
Directly reference specific metrics. Use neutral language. \
Do not give direct financial advice. Do not say "buy", "sell", or "hold"."""


def _build_prompt(
    stock_data: dict,
    peer_data: dict | None = None,
    news: list | None = None,
    peer_news: list | None = None,
) -> str:
    ticker = stock_data.get("ticker", "N/A")
    company = stock_data.get("company_name") or "the company"
    description = stock_data.get("description") or "No business description available."

    if peer_data:
        peer_ticker = peer_data.get("ticker", "N/A")
        peer_company = peer_data.get("company_name") or "the peer company"
        peer_description = peer_data.get("description") or "No business description available."
        comparison_table = _build_comparison_table(stock_data, peer_data)
        preamble = _comparison_preamble(
            ticker, company, description,
            peer_ticker, peer_company, peer_description,
            comparison_table,
        )
        news_block = (
            _format_news_block(ticker, news or [])
            + "\n\n"
            + _format_news_block(peer_ticker, peer_news or [])
        )
        mode_intro = f"You are writing a comparable company analysis memo for {ticker} vs {peer_ticker}."
        sections = _comparison_sections(ticker, peer_ticker)
    else:
        snapshot_table = _build_snapshot_table(stock_data)
        preamble = _data_preamble(ticker, company, description, snapshot_table)
        news_block = _format_news_block(ticker, news or [])
        mode_intro = f"You are writing an equity research memo for {ticker} ({company})."
        sections = _standard_sections(ticker)

    return f"""\
{mode_intro}
{preamble}

{news_block}

Write the memo using EXACTLY the following structure. \
Copy the data table above verbatim into Section 2. \
Keep the total memo under 1200 words.

---

{sections}

---

Formatting rules:
- Clean Markdown only. Bullets, tables, and short paragraphs.
- No sections beyond those listed above.
- If a data point is unavailable for a specific analytical point, acknowledge it and move on.
- In the Recent Developments section, only reference headlines that appear in the RECENT NEWS block.
"""


# ── Public interface ──────────────────────────────────────────────────────────

def generate_equity_memo(
    stock_data: dict,
    peer_data: dict | None = None,
    news: list | None = None,
    peer_news: list | None = None,
) -> str:
    """
    Generate a structured Markdown equity research memo.

    Args:
        stock_data: Financial fields for the primary ticker.
        peer_data:  Optional second ticker — triggers comparison mode.
        news:       Recent news for the primary ticker.
        peer_news:  Recent news for the peer ticker (comparison mode only).

    Raises:
        MissingApiKeyError: GEMINI_API_KEY not set.
        GeminiCallError: API call failed or returned an empty response.
    """
    prompt = _build_prompt(stock_data, peer_data, news, peer_news)
    return call_gemini(prompt, temperature=0.7, system_instruction=_SYSTEM_INSTRUCTION)
