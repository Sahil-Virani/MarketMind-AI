import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from models.schemas import ResearchAgentRequest, ResearchAgentResponse
from services.research_agent import (
    run_research_agent,
    run_research_agent_events,
    ResearchAgentError,
)
from services.database import save_research
from services.gemini_client import (
    MissingApiKeyError,
    QuotaExceededError,
    error_detail,
)

router = APIRouter()


def _build_trace(result: dict) -> dict:
    return {
        "plan":               result["plan"],
        "executed_tasks":     result["executed_tasks"],
        "hypotheses":         result["hypotheses"],
        "companies":          result["companies"],
        "evaluations":        result["evaluations"],
        "contradictions":     result["contradictions"],
        "research_gaps":      result["research_gaps"],
        "confidence_history": result["confidence_history"],
        "critic_reviews":     result["critic_reviews"],
        "iterations_run":     result["iterations_run"],
        "final_confidence":   result["final_confidence"],
    }


# ── Blocking endpoint (kept for backward compatibility / fallback) ────────────

@router.post("/research-agent", response_model=ResearchAgentResponse)
def research_agent_endpoint(request: ResearchAgentRequest) -> ResearchAgentResponse:
    try:
        result = run_research_agent(request.question)
    except MissingApiKeyError as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc))
    except QuotaExceededError as exc:
        raise HTTPException(status_code=429, detail=error_detail(exc))
    except ResearchAgentError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    response = ResearchAgentResponse(
        question=request.question,
        generated_at=datetime.now(timezone.utc),
        report=result["report"],
        research_trace=_build_trace(result),
    )
    save_research(response.question, response.generated_at, response.report, response.research_trace)
    return response


# ── Streaming endpoint (Server-Sent Events) ───────────────────────────────────

def _sse(event: dict) -> str:
    """Format a single dict as an SSE `data:` frame."""
    return f"data: {json.dumps(event)}\n\n"


@router.get("/research-agent/stream")
def research_agent_stream(question: str = Query(..., min_length=1, max_length=1000)):
    """
    Stream the research agent's progress as Server-Sent Events.

    The agent runs the same dynamic pipeline as the POST endpoint, but emits a
    `stage_start` / `stage_complete` / `confidence` event as each step runs, and
    a final `complete` event carrying the full report and research trace.

    Because the HTTP status is committed (200) the moment streaming begins,
    failures are delivered as `{"type": "error", "message": ...}` events rather
    than HTTP error codes.
    """
    # Validate the question with the same rules as the POST body.
    try:
        validated = ResearchAgentRequest(question=question)
    except ValidationError as exc:
        # Surface the first validation message; this happens before streaming starts.
        msg = exc.errors()[0].get("msg", "Invalid question") if exc.errors() else "Invalid question"
        raise HTTPException(status_code=422, detail=msg)

    def event_generator():
        try:
            for event in run_research_agent_events(validated.question):
                if event["type"] == "complete":
                    trace = _build_trace(event["result"])
                    generated_at = datetime.now(timezone.utc)
                    save_research(validated.question, generated_at, event["result"]["report"], trace)
                    payload = {
                        "type": "complete",
                        "question": validated.question,
                        "generated_at": generated_at.isoformat(),
                        "report": event["result"]["report"],
                        "research_trace": trace,
                    }
                    yield _sse(payload)
                else:
                    yield _sse(event)
        except (MissingApiKeyError, QuotaExceededError) as exc:
            yield _sse({"type": "error", **error_detail(exc)})
        except ResearchAgentError as exc:
            yield _sse({"type": "error", "message": str(exc), "kind": "generic", "retryable": True})
        except Exception:
            yield _sse({
                "type": "error",
                "message": "An unexpected error occurred while running the research agent. Please try again.",
                "kind": "generic",
                "retryable": True,
            })

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # disable proxy buffering (nginx etc.)
        },
    )
