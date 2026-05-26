import logging
from fastapi import APIRouter, HTTPException

from app.models.schemas import SearchRequest, SearchResponse
from app.services.search_service import AzureSearchService
from app.services.matching_engine import MatchingEngine

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/search", tags=["Search"])


@router.post("", response_model=SearchResponse)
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
