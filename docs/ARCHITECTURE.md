# Architecture — MarketMind AI

## Overview

A straightforward client-server architecture. The Next.js frontend talks to a FastAPI backend via a single REST endpoint. The backend owns all data fetching and AI calls. PostgreSQL is available for future report persistence but is not required for the MVP.

```
Browser (Next.js)
     |
     | POST /api/memo  { ticker: "AAPL" }
     v
FastAPI Backend
     |-- yfinance (stock data)
     |-- NewsAPI / yfinance news (headlines)
     |-- Google Gemini API (memo generation)
     |
     v (future)
PostgreSQL (saved reports)
```

---

## Frontend — Next.js + TypeScript + Tailwind

### Pages
- `/` — Home: ticker input form
- `/memo/[ticker]` — Results: displays the generated memo

### Key Components
- `TickerInput` — controlled input with validation and submit handler
- `MemoDisplay` — renders the Markdown memo with a styled layout
- `LoadingState` — shown while the API call is in flight
- `ErrorBanner` — shown on invalid ticker or API failure

### API Communication
- One `fetch` call to the FastAPI backend: `POST /api/memo`
- Request body: `{ "ticker": "AAPL" }`
- Response body: `{ "ticker": "AAPL", "generated_at": "...", "memo": "..." }`

### Environment Variable
```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## Backend — FastAPI + Python

### Endpoint
```
POST /api/memo
Body: { "ticker": "string" }
Response: { "ticker", "generated_at", "memo" }
```

### Request Pipeline
1. Validate ticker format.
2. Fetch company profile + financials via yfinance.
3. Fetch recent news headlines (yfinance `.news` or a news API).
4. Assemble a structured prompt and call the Claude API.
5. Return the memo text to the frontend.

### Module Layout
```
backend/
  main.py            # FastAPI app, CORS, route registration
  routers/
    memo.py          # POST /api/memo handler
  services/
    stock_data.py    # yfinance wrapper — profile + financials
    news.py          # news fetching
    ai.py            # Claude API call and prompt assembly
  models/
    schemas.py       # Pydantic request/response models
  .env               # never committed
```

### Environment Variables
```
GEMINI_API_KEY=...
NEWS_API_KEY=...        # only if using NewsAPI
```

### Error Handling
- Unknown ticker → yfinance returns empty data → return 404 with `{ "error": "Ticker not found" }`
- AI API failure → return 502 with a descriptive error message
- Validation failure → FastAPI returns 422 automatically

---

## Database — PostgreSQL (future)

Not wired up in the MVP. Schema placeholder for when report saving is added:

```sql
CREATE TABLE reports (
  id          SERIAL PRIMARY KEY,
  ticker      VARCHAR(10) NOT NULL,
  memo        TEXT NOT NULL,
  generated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

---

## Local Development Setup

```
/
  frontend/    # Next.js app
  backend/     # FastAPI app
  docs/
```

Run both servers locally:
- Backend: `uvicorn main:app --reload` on port 8000
- Frontend: `npm run dev` on port 3000

CORS is configured on the backend to allow `localhost:3000` in development.

---

## Deployment (future, not MVP)
- Backend: Railway or Render (Python container)
- Frontend: Vercel
- Database: Railway PostgreSQL or Supabase
