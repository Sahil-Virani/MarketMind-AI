from fastapi import APIRouter, HTTPException
from models.schemas import MemoRequest, MemoOutput
from services.stock_data import fetch_stock_data, UpstreamError
from services.news import fetch_news
from services.ai import generate_equity_memo
from services.database import save_memo
from services.gemini_client import (
    GeminiCallError,
    MissingApiKeyError,
    QuotaExceededError,
    error_detail,
)

router = APIRouter()


@router.post("/memo", response_model=MemoOutput)
def generate_memo(request: MemoRequest) -> MemoOutput:
    if request.compare_ticker and request.compare_ticker == request.ticker:
        raise HTTPException(
            status_code=400,
            detail="Compare ticker must be different from the main ticker",
        )

    # Fetch primary ticker
    try:
        stock_data = fetch_stock_data(request.ticker)
    except UpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    if stock_data is None:
        raise HTTPException(status_code=404, detail=f"Ticker '{request.ticker}' not found")

    # Fetch peer ticker (comparison mode only)
    peer_data = None
    if request.compare_ticker:
        try:
            peer_data = fetch_stock_data(request.compare_ticker)
        except UpstreamError as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        if peer_data is None:
            raise HTTPException(
                status_code=404,
                detail=f"Comparison ticker '{request.compare_ticker}' not found",
            )

    # Fetch news — never blocks; fetch_news returns [] on any error
    news = fetch_news(request.ticker)
    peer_news = fetch_news(request.compare_ticker) if request.compare_ticker else None

    # Generate memo
    try:
        memo_text = generate_equity_memo(
            stock_data.model_dump(),
            peer_data=peer_data.model_dump() if peer_data else None,
            news=news,
            peer_news=peer_news,
        )
    except MissingApiKeyError as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc))
    except QuotaExceededError as exc:
        # 429: quota exhausted. Detail carries `retryable` so the UI can decide
        # whether to offer a Retry button (futile for a daily cap).
        raise HTTPException(status_code=429, detail=error_detail(exc))
    except GeminiCallError as exc:
        raise HTTPException(status_code=502, detail=error_detail(exc))

    display_ticker = (
        f"{stock_data.ticker} vs {peer_data.ticker}" if peer_data else stock_data.ticker
    )
    output = MemoOutput(
        ticker=display_ticker,
        generated_at=stock_data.generated_at,
        memo=memo_text,
    )
    save_memo(output.ticker, output.generated_at, output.memo)
    return output
