"""
API endpoints for Azure AI Foundry Agent tools
These endpoints are called by the AI agent to perform candidate operations
"""
import logging
from typing import List
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.repositories.candidate_repository import CandidateRepository
from app.models.schemas import SearchRequest, SearchResponse, CandidateOut
from app.services.search_service import AzureSearchService
from app.services.matching_engine import MatchingEngine
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Agent Tools"])


# ── Schemas ──────────────────────────────────────────────────────────────

class CompareRequest(BaseModel):
    candidate_ids: List[str]


class CompareResponse(BaseModel):
    comparison: str
    candidates: List[CandidateOut]


class ShortlistRequest(BaseModel):
    action: str  # "add", "remove", "list"
    candidate_ids: List[str] = []


class ShortlistResponse(BaseModel):
    message: str
    shortlist: List[CandidateOut] = []


# In-memory shortlist storage (simple implementation)
# In production, this should be stored in database per user
SHORTLIST_STORAGE = []


# ── Endpoints ────────────────────────────────────────────────────────────

@router.post("/search", response_model=SearchResponse)
async def search_candidates(request: SearchRequest):
    """
    Search for candidates using hybrid search (keyword + vector) and rank them by match score.
    
    Example request:
    {
        "query": "React + Node engineers available in 2 weeks",
        "top": 10,
        "filters": {"location": "India", "seniority": "Senior"}
    }
    """
    logger.info(f"Search query: {request.query}")
    
    try:
        search_service = AzureSearchService()
        matching_engine = MatchingEngine()
        
        # 1. Execute hybrid search in Azure AI Search
        raw_results = search_service.hybrid_search(
            query=request.query,
            top=request.top,
            filters=request.filters
        )
        
        logger.info(f"Found {len(raw_results)} candidates from Azure AI Search")
        
        if not raw_results:
            return SearchResponse(
                query=request.query,
                total_found=0,
                results=[]
            )
        
        # 2. Rank and score candidates using matching engine
        ranked_candidates = matching_engine.rank_candidates(
            query=request.query,
            raw_results=raw_results
        )
        
        return SearchResponse(
            query=request.query,
            total_found=len(ranked_candidates),
            results=ranked_candidates
        )
        
    except Exception as e:
        logger.error(f"Search failed: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


@router.post("/candidates/compare", response_model=CompareResponse)
async def compare_candidates(request: CompareRequest, db: AsyncSession = Depends(get_db)):
    """
    Compare multiple candidates side-by-side.
    Returns a detailed comparison highlighting strengths, weaknesses, and differences.
    """
    logger.info(f"Comparing {len(request.candidate_ids)} candidates")
    
    if len(request.candidate_ids) < 2:
        raise HTTPException(status_code=400, detail="At least 2 candidates required for comparison")
    
    if len(request.candidate_ids) > 5:
        raise HTTPException(status_code=400, detail="Maximum 5 candidates can be compared at once")
    
    try:
        # Fetch all candidates
        candidates = []
        for candidate_id in request.candidate_ids:
            candidate = await CandidateRepository.get_by_id(db, candidate_id)
            if not candidate:
                raise HTTPException(status_code=404, detail=f"Candidate {candidate_id} not found")
            candidates.append(candidate)
        
        # Generate comparison text
        comparison_text = _generate_comparison(candidates)
        
        # Convert to CandidateOut
        candidates_out = [CandidateOut.model_validate(c) for c in candidates]
        
        return CompareResponse(
            comparison=comparison_text,
            candidates=candidates_out
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Comparison failed: {e}")
        raise HTTPException(status_code=500, detail=f"Comparison failed: {str(e)}")


@router.post("/shortlist", response_model=ShortlistResponse)
async def manage_shortlist(request: ShortlistRequest, db: AsyncSession = Depends(get_db)):
    """
    Manage candidate shortlist.
    Actions: 'add', 'remove', 'list'
    """
    logger.info(f"Shortlist action: {request.action}")
    
    global SHORTLIST_STORAGE
    
    try:
        if request.action == "list":
            # Return current shortlist
            shortlist_candidates = []
            for candidate_id in SHORTLIST_STORAGE:
                candidate = await CandidateRepository.get_by_id(db, candidate_id)
                if candidate:
                    shortlist_candidates.append(CandidateOut.model_validate(candidate))
            
            return ShortlistResponse(
                message=f"Shortlist contains {len(shortlist_candidates)} candidates",
                shortlist=shortlist_candidates
            )
        
        elif request.action == "add":
            # Add candidates to shortlist
            if not request.candidate_ids:
                raise HTTPException(status_code=400, detail="No candidate IDs provided")
            
            added = 0
            for candidate_id in request.candidate_ids:
                # Verify candidate exists
                candidate = await CandidateRepository.get_by_id(db, candidate_id)
                if not candidate:
                    logger.warning(f"Candidate {candidate_id} not found, skipping")
                    continue
                
                # Add to shortlist if not already there
                if candidate_id not in SHORTLIST_STORAGE:
                    SHORTLIST_STORAGE.append(candidate_id)
                    added += 1
            
            return ShortlistResponse(
                message=f"Added {added} candidate(s) to shortlist. Total: {len(SHORTLIST_STORAGE)}",
                shortlist=[]
            )
        
        elif request.action == "remove":
            # Remove candidates from shortlist
            if not request.candidate_ids:
                raise HTTPException(status_code=400, detail="No candidate IDs provided")
            
            removed = 0
            for candidate_id in request.candidate_ids:
                if candidate_id in SHORTLIST_STORAGE:
                    SHORTLIST_STORAGE.remove(candidate_id)
                    removed += 1
            
            return ShortlistResponse(
                message=f"Removed {removed} candidate(s) from shortlist. Total: {len(SHORTLIST_STORAGE)}",
                shortlist=[]
            )
        
        else:
            raise HTTPException(status_code=400, detail=f"Invalid action: {request.action}. Use 'add', 'remove', or 'list'")
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Shortlist operation failed: {e}")
        raise HTTPException(status_code=500, detail=f"Shortlist operation failed: {str(e)}")


# ── Helper Functions ─────────────────────────────────────────────────────

def _generate_comparison(candidates: List) -> str:
    """Generate a detailed comparison of candidates"""
    if not candidates:
        return "No candidates to compare"
    
    comparison = "### Candidate Comparison\n\n"
    
    # Overview table
    comparison += "**Overview:**\n"
    for i, c in enumerate(candidates, 1):
        comparison += f"\n**{i}. {c.full_name or 'Unknown'}**\n"
        comparison += f"- **Role:** {c.current_role or 'Not specified'}\n"
        comparison += f"- **Experience:** {c.total_experience_years or 'N/A'} years\n"
        comparison += f"- **Seniority:** {c.seniority or 'N/A'}\n"
        comparison += f"- **Location:** {c.location or 'Not specified'}\n"
        comparison += f"- **Availability:** {c.availability or 'Not specified'}\n"
    
    # Skills comparison
    comparison += "\n**Skills Comparison:**\n"
    for i, c in enumerate(candidates, 1):
        skills = c.technical_skills or c.skills or []
        skills_text = ", ".join(skills[:10]) if skills else "No skills listed"
        comparison += f"- **{c.full_name}:** {skills_text}\n"
    
    # Strengths
    comparison += "\n**Key Strengths:**\n"
    for i, c in enumerate(candidates, 1):
        strengths = []
        if c.total_experience_years and c.total_experience_years > 5:
            strengths.append("Experienced professional")
        if c.seniority in ["Senior", "Lead", "Principal"]:
            strengths.append("Senior-level")
        if c.technical_score and c.technical_score > 7:
            strengths.append("Strong technical skills")
        if c.communication_score and c.communication_score > 7:
            strengths.append("Excellent communication")
        
        strengths_text = ", ".join(strengths) if strengths else "Standard qualifications"
        comparison += f"- **{c.full_name}:** {strengths_text}\n"
    
    # Availability comparison
    comparison += "\n**Availability:**\n"
    for i, c in enumerate(candidates, 1):
        avail_days = c.availability_days if c.availability_days is not None else "Unknown"
        comparison += f"- **{c.full_name}:** {avail_days} days\n"
    
    return comparison
