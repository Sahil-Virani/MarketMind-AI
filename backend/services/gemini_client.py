"""
Shared Gemini API client used by both Memo Mode and Research Agent Mode.

Features:
  - Exponential-backoff retry on 503 / 429 / timeout
  - Model fallback: gemini-2.5-flash → gemini-2.5-flash-lite after retries
  - Per-call timeout via ThreadPoolExecutor (90 s)
  - User-safe error messages — raw SDK errors are never surfaced to callers

Model notes (free tier):
  - gemini-2.5-flash       ≈ 10 req/min  (primary)
  - gemini-2.5-flash-lite  ≈ 15 req/min, separate quota bucket (fallback)
  - gemini-1.5-flash is RETIRED (404) — do not use.
"""

import os
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

import google.genai as genai
from google.genai import types

PRIMARY_MODEL  = "gemini-2.5-flash"
FALLBACK_MODEL = "gemini-2.5-flash-lite"

_TIMEOUT_S = 90  # seconds per individual SDK call

# Backoff schedule (seconds). The longer final waits give a per-minute 429
# quota window time to reset before we give up on the primary model.
_RETRY_DELAYS = [2, 5, 15, 30]

_OVERLOADED_MSG = (
    "The AI model is temporarily overloaded. Please try again in a moment."
)

_DAILY_QUOTA_MSG = (
    "The daily free-tier request limit for the Gemini API has been reached. "
    "The quota resets at midnight Pacific Time. To remove this limit, enable "
    "billing on your Google AI Studio key."
)


class GeminiCallError(Exception):
    """User-safe error whose message can be sent directly to the frontend."""


class MissingApiKeyError(GeminiCallError):
    """GEMINI_API_KEY is not configured in the environment."""


class QuotaExceededError(GeminiCallError):
    """Free-tier request quota exhausted.

    `retryable` distinguishes a transient per-minute cap (worth retrying) from a
    daily cap (futile until the quota resets). The frontend uses this to decide
    whether to offer a Retry button.
    """

    def __init__(self, message: str, *, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


def error_detail(exc: GeminiCallError) -> dict:
    """Build a structured, frontend-friendly error detail from a GeminiCallError.

    Shape:
      { "message": str, "kind": "quota" | "config" | "generic", "retryable": bool }

    The frontend reads `retryable` to decide whether to show a Retry button, and
    `kind` to pick an icon/label. Plain string messages are also still supported
    on the client for backward compatibility.
    """
    if isinstance(exc, QuotaExceededError):
        return {"message": str(exc), "kind": "quota", "retryable": exc.retryable}
    if isinstance(exc, MissingApiKeyError):
        return {"message": str(exc), "kind": "config", "retryable": False}
    return {"message": str(exc), "kind": "generic", "retryable": True}


# ── Internal helpers ──────────────────────────────────────────────────────────

def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise MissingApiKeyError(
            "GEMINI_API_KEY is not set. Add it to backend/.env and restart the server."
        )
    return genai.Client(api_key=api_key)


def _is_retryable(exc: Exception) -> bool:
    """503 (overloaded), 429 (rate-limited), and timeout errors are worth retrying."""
    msg = str(exc).lower()
    return (
        "503" in msg
        or "unavailable" in msg
        or "429" in msg
        or "too many requests" in msg
        or "timeout" in msg
        or "timed out" in msg
    )


def _is_quota_429(exc: Exception) -> bool:
    """True if the exception is a 429 caused by quota exhaustion (vs other 429s)."""
    msg = str(exc).lower()
    return "429" in msg and ("resource_exhausted" in msg or "exceeded your current quota" in msg)


def _is_daily_quota(exc: Exception) -> bool:
    """True if a quota 429 is the *daily* free-tier cap (resets at midnight PT)
    rather than a transient per-minute cap.

    Google's 429 payload tags the violated quota with a duration. Per-day caps
    show 'perday' / 'per_day'; per-minute caps show 'perminute' / 'per_minute'.
    When the duration isn't present, the daily metric name is the tell.
    """
    msg = str(exc).lower()
    if "perminute" in msg or "per_minute" in msg or "per minute" in msg:
        return False  # explicitly a per-minute cap → transient
    return "perday" in msg or "per_day" in msg or "per day" in msg or "free_tier_requests" in msg


def _sdk_call(
    client: genai.Client,
    model: str,
    prompt: str,
    temperature: float,
    system_instruction: str,
) -> str:
    """Single raw SDK call — no retry, no timeout. Raises SDK exceptions directly."""
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
        ),
    )
    text = getattr(response, "text", None)
    if not text or not text.strip():
        raise GeminiCallError(
            "The AI model returned an empty response. "
            "The request may have been blocked by safety filters."
        )
    return text.strip()


def _call_with_timeout(client: genai.Client, model: str, prompt: str, temperature: float, system_instruction: str) -> str:
    """Wrap _sdk_call with a hard wall-clock timeout."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_sdk_call, client, model, prompt, temperature, system_instruction)
        try:
            return future.result(timeout=_TIMEOUT_S)
        except FuturesTimeout:
            raise TimeoutError(f"The AI model did not respond within {_TIMEOUT_S} seconds.")


# ── Public interface ──────────────────────────────────────────────────────────

def call_gemini(
    prompt: str,
    temperature: float = 0.7,
    system_instruction: str = "",
    model: str = PRIMARY_MODEL,
) -> str:
    """
    Call Gemini with automatic retry, model fallback, and timeout.

    Retry policy:
      - Up to 4 attempts on the primary model with 2 s → 5 s → 15 s → 30 s backoff.
      - Only 503 / 429 / timeout errors are retried; other errors fail fast.

    Fallback:
      - If the primary model exhausts all retries, one attempt is made on
        gemini-2.5-flash-lite before raising a user-friendly error.

    Quota handling:
      - A *daily* free-tier quota 429 fails fast with a QuotaExceededError
        (retryable=False) and skips the fallback — both free models share the
        same daily bucket, so retrying or switching models cannot help until the
        quota resets. A *per-minute* quota 429 is treated as transient.

    Raises:
      MissingApiKeyError   – GEMINI_API_KEY is not set (safe for 500 response).
      QuotaExceededError   – Free-tier quota exhausted (subclass of GeminiCallError).
      GeminiCallError      – Any other failure (safe for 502 response).
    """
    client = _get_client()  # raises MissingApiKeyError immediately if key absent

    last_exc: Exception | None = None
    exhausted_retryable = False

    for i, delay in enumerate(_RETRY_DELAYS):
        try:
            return _call_with_timeout(client, model, prompt, temperature, system_instruction)
        except GeminiCallError:
            raise  # empty / safety-blocked — not transient, don't retry
        except Exception as exc:
            last_exc = exc
            # Daily quota exhausted: retrying and switching models are both futile
            # (shared daily bucket). Fail fast with an honest message.
            if _is_quota_429(exc) and _is_daily_quota(exc):
                raise QuotaExceededError(_DAILY_QUOTA_MSG, retryable=False) from exc
            if not _is_retryable(exc):
                break  # non-transient (auth, bad request, …) — fail fast, no fallback
            exhausted_retryable = True
            if i < len(_RETRY_DELAYS) - 1:
                time.sleep(delay)

    # Only try fallback for transient capacity errors (503 / 429 / timeout).
    # Auth or invalid-request errors will fail on the fallback too — skip it.
    if model == PRIMARY_MODEL and exhausted_retryable:
        try:
            return _call_with_timeout(
                client, FALLBACK_MODEL, prompt, temperature, system_instruction
            )
        except QuotaExceededError:
            raise
        except Exception as exc:
            # Fallback also hit a daily cap → surface the honest quota message.
            if _is_quota_429(exc) and _is_daily_quota(exc):
                raise QuotaExceededError(_DAILY_QUOTA_MSG, retryable=False) from exc

    # Exhausted everything. If the last error we saw was any kind of quota 429,
    # call it a (transient/per-minute) quota issue; otherwise generic overload.
    if last_exc is not None and _is_quota_429(last_exc):
        raise QuotaExceededError(
            "The Gemini API rate limit was hit repeatedly. Please wait a minute and try again.",
            retryable=True,
        ) from last_exc

    raise GeminiCallError(_OVERLOADED_MSG)
