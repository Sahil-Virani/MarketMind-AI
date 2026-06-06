import yfinance as yf
from models.schemas import MemoResponse
from datetime import datetime, timezone


class UpstreamError(Exception):
    """Raised when Yahoo Finance returns an unexpected error (e.g. rate limit)."""


def fetch_stock_data(ticker: str) -> MemoResponse | None:
    """
    Fetch company profile and financial metrics for a ticker via yfinance.
    Returns None if the ticker is not recognised.
    Raises UpstreamError on network / rate-limit failures.
    """
    try:
        info = yf.Ticker(ticker).info
    except Exception as exc:
        raise UpstreamError(f"Failed to fetch data from Yahoo Finance: {exc}") from exc

    # yfinance 1.x returns {'trailingPegRatio': None} for unknown tickers
    company_name = info.get("longName") or info.get("shortName")
    if not company_name:
        return None

    return MemoResponse(
        ticker=ticker,
        company_name=company_name,
        sector=info.get("sector"),
        industry=info.get("industry"),
        description=info.get("longBusinessSummary"),
        market_cap=info.get("marketCap"),
        current_price=info.get("currentPrice"),
        trailing_pe=info.get("trailingPE"),
        eps=info.get("trailingEps"),
        revenue=info.get("totalRevenue"),
        gross_margin=info.get("grossMargins"),
        debt_to_equity=info.get("debtToEquity"),
        week_52_high=info.get("fiftyTwoWeekHigh"),
        week_52_low=info.get("fiftyTwoWeekLow"),
        generated_at=datetime.now(timezone.utc),
        memo=None,
    )
