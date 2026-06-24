from fastapi import APIRouter, HTTPException

from models.schemas import (
    MemoHistoryDetail,
    MemoHistoryItem,
    ResearchHistoryDetail,
    ResearchHistoryItem,
)
from services.database import (
    get_memo_by_id,
    get_memo_history,
    get_research_by_id,
    get_research_history,
)

router = APIRouter()


@router.get("/history/memos", response_model=list[MemoHistoryItem])
def list_memos():
    return get_memo_history()


@router.get("/history/memos/{id}", response_model=MemoHistoryDetail)
def get_memo(id: int):
    row = get_memo_by_id(id)
    if not row:
        raise HTTPException(status_code=404, detail="Memo not found")
    return row


@router.get("/history/research", response_model=list[ResearchHistoryItem])
def list_research():
    return get_research_history()


@router.get("/history/research/{id}", response_model=ResearchHistoryDetail)
def get_research(id: int):
    row = get_research_by_id(id)
    if not row:
        raise HTTPException(status_code=404, detail="Research result not found")
    return row
