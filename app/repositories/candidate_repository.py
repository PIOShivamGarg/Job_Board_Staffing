import logging
from typing import List, Optional
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.candidate import Candidate
from app.models.schemas import CandidateBase

logger = logging.getLogger(__name__)


class CandidateRepository:
    """Database operations for Candidate model."""

    @staticmethod
    async def create(db: AsyncSession, candidate_data: CandidateBase, candidate_id: str, raw_text: str = "") -> Candidate:
        """Create a new candidate record."""
        candidate = Candidate(
            id=candidate_id,
            full_name=candidate_data.full_name,
            email=candidate_data.email,
            phone=candidate_data.phone,
            skills=candidate_data.skills,
            technical_skills=candidate_data.technical_skills,
            soft_skills=candidate_data.soft_skills,
            total_experience_years=candidate_data.total_experience_years,
            seniority=candidate_data.seniority,
            current_role=candidate_data.current_role,
            roles_played=candidate_data.roles_played,
            domains=candidate_data.domains,
            location=candidate_data.location,
            availability=candidate_data.availability,
            availability_days=candidate_data.availability_days,
            technical_score=candidate_data.technical_score,
            communication_score=candidate_data.communication_score,
            hiring_decision=candidate_data.hiring_decision,
            source=candidate_data.source,
            source_file_name=candidate_data.source_file_name,
            source_file_url=candidate_data.source_file_url,
            raw_text=raw_text,
            indexed="no",
        )
        db.add(candidate)
        await db.commit()
        await db.refresh(candidate)
        logger.info(f"Created candidate: {candidate.id} - {candidate.full_name}")
        return candidate

    @staticmethod
    async def get_by_id(db: AsyncSession, candidate_id: str) -> Optional[Candidate]:
        """Get a candidate by ID."""
        result = await db.execute(select(Candidate).where(Candidate.id == candidate_id))
        return result.scalars().first()

    @staticmethod
    async def list_all(db: AsyncSession, skip: int = 0, limit: int = 100) -> List[Candidate]:
        """List all candidates with pagination."""
        result = await db.execute(select(Candidate).offset(skip).limit(limit))
        return list(result.scalars().all())

    @staticmethod
    async def update_indexed_status(db: AsyncSession, candidate_id: str, status: str) -> bool:
        """Update the indexed status of a candidate."""
        candidate = await CandidateRepository.get_by_id(db, candidate_id)
        if candidate:
            candidate.indexed = status
            await db.commit()
            return True
        return False

    @staticmethod
    async def delete_by_id(db: AsyncSession, candidate_id: str) -> bool:
        """Delete a candidate by ID."""
        result = await db.execute(delete(Candidate).where(Candidate.id == candidate_id))
        await db.commit()
        return result.rowcount > 0

    @staticmethod
    async def exists(db: AsyncSession, candidate_id: str) -> bool:
        """Check if a candidate exists."""
        result = await db.execute(select(Candidate.id).where(Candidate.id == candidate_id))
        return result.scalars().first() is not None

    @staticmethod
    async def count(db: AsyncSession) -> int:
        """Count total candidates."""
        result = await db.execute(select(Candidate))
        return len(list(result.scalars().all()))
