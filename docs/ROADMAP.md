# Roadmap — MarketMind AI

## Phase 1 — MVP (current focus)
Goal: end-to-end working app, locally runnable.

- [ ] Scaffold FastAPI backend with `/api/memo` endpoint
- [ ] Integrate yfinance for company profile and financial metrics
- [ ] Integrate news fetching (yfinance `.news`)
- [ ] Write prompt and integrate Gemini API for memo generation
- [ ] Scaffold Next.js frontend
- [ ] Build `TickerInput` component
- [ ] Build `MemoDisplay` component (Markdown rendering)
- [ ] Wire frontend to backend API
- [ ] Basic error handling (invalid ticker, API failure)
- [ ] README with setup instructions

**Done when:** entering `AAPL` in the browser produces a readable, accurate memo.

---

## Phase 2 — Polish & Reliability
Goal: make it demo-ready and portfolio-presentable.

- [ ] Loading skeleton / progress indicator during generation
- [ ] Improved error messages with user guidance
- [ ] Mobile-responsive layout
- [ ] Retry logic on transient API failures
- [ ] Rate limit the `/api/memo` endpoint (prevent abuse)
- [ ] Input history (last 5 tickers, stored in localStorage)
- [ ] "Copy memo" button
- [ ] Deploy backend (Render or Railway)
- [ ] Deploy frontend (Vercel)

---

## Phase 3 — Report Persistence
Goal: let users save and revisit memos.

- [ ] Stand up PostgreSQL
- [ ] `POST /api/memo` saves each generated report to DB
- [ ] `GET /api/reports` lists saved reports
- [ ] `GET /api/reports/{id}` fetches a specific report
- [ ] Frontend: "Saved Reports" page
- [ ] Frontend: link to re-open a past memo

---

## Phase 4 — Enhanced Data & Analysis
Goal: richer memos with better data.

- [ ] Add Alpha Vantage as a fallback data source
- [ ] Include analyst consensus ratings (if available via free tier)
- [ ] Pull in income statement / balance sheet summary
- [ ] Add a "Comparable Companies" section to the memo
- [ ] Optional: chart of 1-year price history embedded in the memo page

---

## Phase 5 — Auth & Multi-User (if needed)
Goal: make it shareable as a real product.

- [ ] Add authentication (Clerk or NextAuth)
- [ ] Reports tied to user accounts
- [ ] Public shareable memo URLs

---

## Not Planned
- Real trading or brokerage connections
- Payments / subscriptions
- Real-time price streaming
