from sqlalchemy import Column, String, Float, Text, DateTime, JSON
from sqlalchemy.sql import func
from app.db.database import Base


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(String, primary_key=True)
    full_name = Column(String, nullable=True)
    email = Column(String, nullable=True)
    phone = Column(String, nullable=True)

    # Skills stored as JSON list: ["React", "Node.js", "Azure"]
    skills = Column(JSON, nullable=True)
    technical_skills = Column(JSON, nullable=True)
    soft_skills = Column(JSON, nullable=True)

    total_experience_years = Column(Float, nullable=True)
    seniority = Column(String, nullable=True)

    current_role = Column(String, nullable=True)
    roles_played = Column(JSON, nullable=True)

    # Domains: ["Healthcare", "Retail", "Finance"]
    domains = Column(JSON, nullable=True)

    location = Column(String, nullable=True)
    availability = Column(String, nullable=True)
    availability_days = Column(Float, nullable=True)

    # Interview signals
    technical_score = Column(Float, nullable=True)
    communication_score = Column(Float, nullable=True)
    hiring_decision = Column(String, nullable=True)

    # Source metadata
    source = Column(String, nullable=True)
    source_file_name = Column(String, nullable=True)
    source_file_url = Column(String, nullable=True)

    # Raw extracted text (for re-processing)
    raw_text = Column(Text, nullable=True)

    # Azure AI Search sync flag
    indexed = Column(String, default="no")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())