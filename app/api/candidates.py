import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.schemas import CandidateOut
from app.repositories.candidate_repository import CandidateRepository

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/candidates", tags=["Candidates"])


@router.get("", response_model=List[CandidateOut])
async def list_candidates(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """
    List all candidates with pagination.
    """
    candidates = await CandidateRepository.list_all(db, skip=skip, limit=limit)
    return candidates


@router.get("/{candidate_id}", response_model=CandidateOut)
async def get_candidate(candidate_id: str, db: AsyncSession = Depends(get_db)):
    """
    Get a specific candidate by ID.
    """
    candidate = await CandidateRepository.get_by_id(db, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail=f"Candidate {candidate_id} not found")
    return candidate


@router.delete("/{candidate_id}")
async def delete_candidate(candidate_id: str, db: AsyncSession = Depends(get_db)):
    """
    Delete a candidate by ID.
    """
    deleted = await CandidateRepository.delete_by_id(db, candidate_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Candidate {candidate_id} not found")
    return {"message": f"Candidate {candidate_id} deleted successfully"}


@router.get("/stats/count")
async def get_candidate_count(db: AsyncSession = Depends(get_db)):
    """
    Get total count of candidates in the database.
    """
    count = await CandidateRepository.count(db)
    return {"total_candidates": count}
