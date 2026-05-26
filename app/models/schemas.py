from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime


class CandidateBase(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    skills: Optional[List[str]] = []
    technical_skills: Optional[List[str]] = []
    soft_skills: Optional[List[str]] = []
    total_experience_years: Optional[float] = None
    seniority: Optional[str] = None
    current_role: Optional[str] = None
    roles_played: Optional[List[str]] = []
    domains: Optional[List[str]] = []
    location: Optional[str] = None
    availability: Optional[str] = None
    availability_days: Optional[float] = None
    technical_score: Optional[float] = None
    communication_score: Optional[float] = None
    hiring_decision: Optional[str] = None
    source: Optional[str] = None
    source_file_name: Optional[str] = None
    source_file_url: Optional[str] = None


class CandidateOut(CandidateBase):
    id: str
    indexed: Optional[str] = "no"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ── Search ──────────────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str                              # e.g. "React + Node engineers available in 2 weeks"
    top: int = 10                           # number of results
    filters: Optional[dict] = {}            # e.g. {"location": "India", "seniority": "Senior"}


class MatchedCandidate(BaseModel):
    candidate: CandidateOut
    match_score: float
    match_type: str                         # Direct / Near Match / Adjacent
    matched_skills: List[str] = []
    missing_skills: List[str] = []
    explanation: str = ""


class SearchResponse(BaseModel):
    query: str
    total_found: int
    results: List[MatchedCandidate]


# ── Ingestion ────────────────────────────────────────────────────────────────

class IngestResponse(BaseModel):
    message: str
    files_found: int
    files_processed: int
    failed: List[str] = []