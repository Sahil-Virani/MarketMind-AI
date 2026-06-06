# MVP Specification — MarketMind AI

## Problem
Retail investors and students lack access to professional-grade equity research. Writing a basic investment memo manually takes hours.

## Solution
A web app where a user enters a stock ticker and receives a structured, AI-generated equity research memo in seconds.

---

## User Flow

1. User lands on the home page.
2. User types a ticker (e.g. `AAPL`) into a search box and submits.
3. A loading state shows while the backend fetches data and calls the AI.
4. The finished memo is displayed on a results page.
5. User can copy the memo or start a new search.

---

## Core Features (MVP)

### 1. Ticker Input
- Single text input, uppercase-normalized.
- Basic validation: non-empty, alphanumeric, max 5 chars.
- Submit on Enter or button click.

### 2. Data Fetching (Backend)
The backend collects three data categories before calling the AI:

| Category | Fields |
|---|---|
| Company Profile | Name, sector, industry, description, market cap, exchange |
| Financial Metrics | P/E ratio, EPS, revenue (TTM), gross margin, debt/equity, 52-week high/low, current price |
| Recent News | Up to 5 headlines with source and date (last 30 days) |

### 3. AI Memo Generation
Claude receives the collected data and returns a structured memo with these sections:

- **Company Overview** — what the company does and its market position
- **Financial Snapshot** — key metrics with brief commentary
- **Recent Developments** — summary of news and what it means
- **Risks** — 2–3 key risks
- **Analyst Perspective** — a neutral, balanced concluding view

The memo is returned as plain text (Markdown-formatted).

### 4. Memo Display
- Rendered Markdown in a clean, readable layout.
- Shows the ticker and timestamp at the top.
- "New Search" button to reset.

---

## Out of Scope for MVP
- User accounts / authentication
- Saving or history of past reports
- Payments
- Real-time price streaming
- Brokerage integrations
- Comparative analysis (multiple tickers)
- PDF export

---

## Success Criteria
- A user can go from ticker input to a readable memo in under 30 seconds.
- The memo covers all five sections without hallucinating data not provided to the model.
- The app handles an invalid ticker gracefully with a clear error message.
