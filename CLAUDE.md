# MarketMind AI

## Goal
Build an AI-powered equity research assistant that generates professional investment memos from stock tickers.

## MVP Scope
- User enters a stock ticker
- App fetches company profile
- App fetches basic financial metrics
- App fetches recent news
- AI generates a structured equity research memo
- Reports can eventually be saved

## Tech Stack
Frontend: Next.js, TypeScript, Tailwind
Backend: FastAPI, Python
Database: PostgreSQL
AI: Google Gemini API
Data: yfinance or Alpha Vantage

## Rules
- Do not overengineer.
- Build the MVP first.
- Do not add authentication yet.
- Do not add payments.
- Do not add real trading or brokerage connections.
- Never hardcode API keys.
- Use environment variables.
- Ask before adding major dependencies.
- After every feature, explain how to run and test it.