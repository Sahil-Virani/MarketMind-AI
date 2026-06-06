from dataclasses import dataclass
from datetime import datetime
import yfinance as yf


@dataclass
class NewsItem:
    title: str
    publisher: str
    published_at: str  # human-readable, e.g. "Jun 04, 2026"
    url: str           # empty string if unavailable


def _parse_item(raw: dict) -> "NewsItem | None":
    """
    Parse one yfinance 1.x news entry (nested under raw["content"]).
    Returns None if essential fields are missing or malformed.
    """
    try:
        content = raw.get("content") or {}

        title = (content.get("title") or "").strip()
        if not title:
            return None

        # Publisher
        provider = content.get("provider") or {}
        publisher = (provider.get("displayName") or "Unknown source").strip()

        # Published date
        pub_date = content.get("pubDate") or ""
        if pub_date:
            try:
                dt = datetime.fromisoformat(pub_date.replace("Z", "+00:00"))
                published_at = dt.strftime("%b %d, %Y")
            except ValueError:
                published_at = pub_date
        else:
            published_at = "Date unavailable"

        # URL — prefer canonicalUrl, fall back to clickThroughUrl
        canonical = content.get("canonicalUrl") or {}
        click = content.get("clickThroughUrl") or {}
        url = (canonical.get("url") or click.get("url") or "").strip()

        return NewsItem(title=title, publisher=publisher, published_at=published_at, url=url)
    except Exception:
        return None


def fetch_news(ticker: str, max_items: int = 5) -> list[NewsItem]:
    """
    Return up to max_items recent news items for ticker.
    Never raises — returns an empty list on any error.
    """
    try:
        raw_items = yf.Ticker(ticker).news or []
        results: list[NewsItem] = []
        for raw in raw_items:
            item = _parse_item(raw)
            if item is not None:
                results.append(item)
            if len(results) >= max_items:
                break
        return results
    except Exception:
        return []
