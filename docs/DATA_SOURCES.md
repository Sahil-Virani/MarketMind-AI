# Data Sources — MarketMind AI

## Primary: yfinance (MVP)

**What it is:** Open-source Python library that scrapes Yahoo Finance. No API key required.

**Why:** Zero cost, no sign-up, covers everything needed for the MVP.

**Data available:**
| Field | yfinance attribute |
|---|---|
| Company name | `info["longName"]` |
| Sector / Industry | `info["sector"]`, `info["industry"]` |
| Business description | `info["longBusinessSummary"]` |
| Market cap | `info["marketCap"]` |
| Current price | `info["currentPrice"]` |
| P/E ratio (trailing) | `info["trailingPE"]` |
| EPS (trailing) | `info["trailingEps"]` |
| Revenue (TTM) | `info["totalRevenue"]` |
| Gross margin | `info["grossMargins"]` |
| Debt-to-equity | `info["debtToEquity"]` |
| 52-week high / low | `info["fiftyTwoWeekHigh"]`, `info["fiftyTwoWeekLow"]` |
| Recent news | `Ticker.news` — list of headlines, URLs, timestamps |

**Limitations:**
- Rate limits are informal and undocumented; aggressive polling can get blocked.
- Data can lag by 15–20 minutes for prices.
- Some fields (e.g. `trailingPE`) may be `None` for companies without earnings.
- Yahoo Finance scraping has historically broken with site changes; yfinance maintainers patch it but there can be gaps.

**Handling missing fields:** The `stock_data.py` service should return `None` for any missing field and the prompt should instruct Gemini to omit sections where data is unavailable rather than guessing.

---

## News: yfinance `.news` (MVP)

`ticker.news` returns a list of recent articles with:
- `title`
- `publisher`
- `providerPublishTime` (Unix timestamp)
- `link`

Use up to 5 most recent articles. No API key needed.

**Limitation:** Coverage is limited to what Yahoo Finance surfaces. Not as comprehensive as a dedicated news API.

---

## Optional Fallback: Alpha Vantage (Phase 2+)

**What it is:** Dedicated financial data API with a free tier.

**Free tier limits:** 25 requests/day, 5 requests/minute.

**Why consider it:** More reliable than yfinance for financial statement data; official API with versioned endpoints.

**Requires:** `ALPHA_VANTAGE_API_KEY` environment variable.

**Relevant endpoints:**
- `OVERVIEW` — company profile and key metrics (replaces most of `yfinance.info`)
- `INCOME_STATEMENT` — annual and quarterly income statements
- `BALANCE_SHEET`
- `NEWS_SENTIMENT` — news with sentiment scores (useful for Phase 4)

**Decision:** Not used in MVP. If yfinance proves unreliable during development, swap in Alpha Vantage for the `OVERVIEW` call.

---

## AI: Google Gemini API

**Model:** `gemini-2.5-flash`

Chosen because it is available on the free tier of the Google AI Studio API (no billing required), handles structured long-form text generation well, and has a generous rate limit (10 RPM, 250 requests/day) that is more than sufficient for a personal portfolio project.

**Usage pattern:** One API call per memo generation. Input is a structured prompt containing the fetched data. Output is Markdown text.

**Requires:** `GEMINI_API_KEY` environment variable. Obtain one free at https://aistudio.google.com/apikey.

**Python SDK:** `google-genai` (the official Google Gen AI Python SDK).

**Prompt strategy:**
- System instruction defines the role ("You are a professional equity research analyst...") and output format.
- User turn contains the structured data block and the instruction to write the memo.
- Temperature: default is fine; memo generation benefits from some variation.

**Cost:** Free tier — $0 for personal/dev use within the daily quota (250 requests/day on `gemini-2.5-flash`).

**Free tier limits to keep in mind:**
- 10 requests per minute (RPM)
- 250 requests per day
- 1 million token context window per request

---

## Environment Variables Summary

```
# backend/.env
GEMINI_API_KEY=...               # required — get free key at aistudio.google.com/apikey
ALPHA_VANTAGE_API_KEY=...        # optional, Phase 2+
NEWS_API_KEY=...                 # optional, if switching to NewsAPI
```

No API keys belong in source control or in the frontend.
