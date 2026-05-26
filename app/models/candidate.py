from sqlalchemy import Column, String, Float, Text, DateTime, JSON
from sqlalchemy.sql import func
from app.db.database import Base


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(String, primary_key=True)          # e.g. sha256 of file name
    full_name = Column(String, nullable=True)
    email = Column(String, nullable=True)
    phone = Column(String, nullable=True)

    # Skills stored as JSON list: ["React", "Node.js", "Azure"]
    skills = Column(JSON, nullable=True)
    technical_skills = Column(JSON, nullable=True)
    soft_skills = Column(JSON, nullable=True)

    total_experience_years = Column(Float, nullable=True)
    seniority = Column(String, nullable=True)       # Junior / Mid / Senior

    current_role = Column(String, nullable=True)
    roles_played = Column(JSON, nullable=True)      # list of past roles

    # Domains: ["Healthcare", "Retail", "Finance"]
    domains = Column(JSON, nullable=True)

    location = Column(String, nullable=True)
    availability = Column(String, nullable=True)    # "Immediate", "2 weeks", etc.
    availability_days = Column(Float, nullable=True)  # normalized to days

    # Interview signals
    technical_score = Column(Float, nullable=True)
    communication_score = Column(Float, nullable=True)
    hiring_decision = Column(String, nullable=True)  # Selected / Rejected / On Hold

    # Source metadata
    source = Column(String, nullable=True)           # "SharePoint", "ATS", etc.
    source_file_name = Column(String, nullable=True)
    source_file_url = Column(String, nullable=True)

    # Raw extracted text (for re-processing)
    raw_text = Column(Text, nullable=True)

    # Azure AI Search sync flag
    indexed = Column(String, default="no")           # "yes" / "no" / "failed"

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())