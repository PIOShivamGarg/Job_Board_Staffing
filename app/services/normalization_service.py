"""
Data Normalization Service
Standardizes extracted candidate data for consistency.
"""

import re
import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


class NormalizationService:
    """Normalizes skills, roles, locations, and availability."""

    # ── Skill Normalization Dictionary ─────────────────────────────────────
    SKILL_MAPPING = {
        # JavaScript & Frameworks
        "reactjs": "React",
        "react.js": "React",
        "react js": "React",
        "vuejs": "Vue.js",
        "vue": "Vue.js",
        "angularjs": "Angular",
        "angular.js": "Angular",
        "nextjs": "Next.js",
        "next.js": "Next.js",
        
        # Backend
        "nodejs": "Node.js",
        "node": "Node.js",
        "node js": "Node.js",
        "expressjs": "Express.js",
        "express": "Express.js",
        
        # .NET
        ".net core": ".NET",
        "dotnet core": ".NET",
        "dotnet": ".NET",
        "asp.net": "ASP.NET",
        "c#": "C#",
        "csharp": "C#",
        
        # Python
        "python3": "Python",
        "py": "Python",
        "django": "Django",
        "flask": "Flask",
        "fastapi": "FastAPI",
        
        # Java
        "java": "Java",
        "spring boot": "Spring Boot",
        "springboot": "Spring Boot",
        "spring": "Spring",
        
        # Databases
        "postgresql": "PostgreSQL",
        "postgres": "PostgreSQL",
        "mysql": "MySQL",
        "mongodb": "MongoDB",
        "mongo": "MongoDB",
        "mssql": "SQL Server",
        "sql server": "SQL Server",
        "sqlserver": "SQL Server",
        
        # Cloud
        "aws": "AWS",
        "amazon web services": "AWS",
        "azure": "Azure",
        "microsoft azure": "Azure",
        "gcp": "Google Cloud",
        "google cloud platform": "Google Cloud",
        
        # DevOps
        "docker": "Docker",
        "kubernetes": "Kubernetes",
        "k8s": "Kubernetes",
        "jenkins": "Jenkins",
        "ci/cd": "CI/CD",
        "terraform": "Terraform",
        
        # Testing
        "selenium": "Selenium",
        "jest": "Jest",
        "pytest": "Pytest",
        "junit": "JUnit",
        
        # Other
        "git": "Git",
        "github": "GitHub",
        "gitlab": "GitLab",
        "rest api": "REST API",
        "restful api": "REST API",
        "graphql": "GraphQL",
    }

    # ── Role Normalization Dictionary ──────────────────────────────────────
    ROLE_MAPPING = {
        "sdet": "QA Automation Engineer",
        "qa engineer": "QA Engineer",
        "test engineer": "QA Engineer",
        "software test engineer": "QA Engineer",
        
        "full stack dev": "Full Stack Developer",
        "fullstack developer": "Full Stack Developer",
        "full-stack engineer": "Full Stack Developer",
        
        "fe developer": "Frontend Developer",
        "front end developer": "Frontend Developer",
        "front-end developer": "Frontend Developer",
        "ui developer": "Frontend Developer",
        
        "be developer": "Backend Developer",
        "back end developer": "Backend Developer",
        "back-end developer": "Backend Developer",
        "backend engineer": "Backend Developer",
        
        "devops engineer": "DevOps Engineer",
        "sre": "Site Reliability Engineer",
        "site reliability engineer": "Site Reliability Engineer",
        
        "data scientist": "Data Scientist",
        "ml engineer": "Machine Learning Engineer",
        "machine learning engineer": "Machine Learning Engineer",
        
        "software engineer": "Software Engineer",
        "software developer": "Software Developer",
        "programmer": "Software Developer",
        
        "tech lead": "Technical Lead",
        "technical lead": "Technical Lead",
        "team lead": "Team Lead",
        
        "project manager": "Project Manager",
        "program manager": "Program Manager",
        "product manager": "Product Manager",
    }

    # ── Location Normalization Dictionary ──────────────────────────────────
    LOCATION_MAPPING = {
        # India
        "bangalore": "Bengaluru, India",
        "bengaluru": "Bengaluru, India",
        "blr": "Bengaluru, India",
        "hyderabad": "Hyderabad, India",
        "hyd": "Hyderabad, India",
        "delhi": "Delhi, India",
        "new delhi": "Delhi, India",
        "mumbai": "Mumbai, India",
        "pune": "Pune, India",
        "chennai": "Chennai, India",
        "kolkata": "Kolkata, India",
        "gurgaon": "Gurgaon, India",
        "gurugram": "Gurgaon, India",
        "noida": "Noida, India",
        
        # USA
        "ny": "New York, USA",
        "nyc": "New York, USA",
        "new york": "New York, USA",
        "sf": "San Francisco, USA",
        "san francisco": "San Francisco, USA",
        "seattle": "Seattle, USA",
        "austin": "Austin, USA",
        "boston": "Boston, USA",
        "chicago": "Chicago, USA",
        "la": "Los Angeles, USA",
        "los angeles": "Los Angeles, USA",
        "dallas": "Dallas, USA",
        "denver": "Denver, USA",
        
        # Other
        "remote": "Remote",
        "work from home": "Remote",
        "wfh": "Remote",
    }

    # ── Availability Patterns ──────────────────────────────────────────────
    AVAILABILITY_PATTERNS = [
        (r"immediate(ly)?", 0),
        (r"(\d+)\s*days?", lambda m: int(m.group(1))),
        (r"(\d+)\s*weeks?", lambda m: int(m.group(1)) * 7),
        (r"(\d+)\s*months?", lambda m: int(m.group(1)) * 30),
        (r"1\s*week", 7),
        (r"2\s*weeks?", 14),
        (r"notice period", None),  # Keep as is
    ]

    # ══════════════════════════════════════════════════════════════════════
    # NORMALIZATION METHODS
    # ══════════════════════════════════════════════════════════════════════

    @classmethod
    def normalize_skill(cls, skill: str) -> str:
        """Normalize a single skill."""
        if not skill:
            return skill
        
        skill_lower = skill.strip().lower()
        return cls.SKILL_MAPPING.get(skill_lower, skill.strip())

    @classmethod
    def normalize_skills(cls, skills: Optional[List[str]]) -> List[str]:
        """Normalize a list of skills."""
        if not skills:
            return []
        
        normalized = [cls.normalize_skill(s) for s in skills if s]
        # Remove duplicates while preserving order
        seen = set()
        result = []
        for skill in normalized:
            if skill.lower() not in seen:
                seen.add(skill.lower())
                result.append(skill)
        
        logger.debug(f"Normalized skills: {skills} → {result}")
        return result

    @classmethod
    def normalize_role(cls, role: str) -> str:
        """Normalize a job role/title."""
        if not role:
            return role
        
        role_lower = role.strip().lower()
        normalized = cls.ROLE_MAPPING.get(role_lower, role.strip())
        
        if normalized != role.strip():
            logger.debug(f"Normalized role: {role} → {normalized}")
        
        return normalized

    @classmethod
    def normalize_roles(cls, roles: Optional[List[str]]) -> List[str]:
        """Normalize a list of roles."""
        if not roles:
            return []
        
        return [cls.normalize_role(r) for r in roles if r]

    @classmethod
    def normalize_location(cls, location: str) -> str:
        """Normalize a location."""
        if not location:
            return location
        
        location_lower = location.strip().lower()
        normalized = cls.LOCATION_MAPPING.get(location_lower, location.strip())
        
        if normalized != location.strip():
            logger.debug(f"Normalized location: {location} → {normalized}")
        
        return normalized

    @classmethod
    def normalize_availability_days(cls, availability: Optional[str]) -> Optional[int]:
        """
        Extract numeric days from availability text.
        Examples:
        - "Immediate" → 0
        - "2 weeks" → 14
        - "15 days notice period" → 15
        - "1 month" → 30
        """
        if not availability:
            return None
        
        availability_lower = availability.lower().strip()
        
        for pattern, value in cls.AVAILABILITY_PATTERNS:
            match = re.search(pattern, availability_lower)
            if match:
                if callable(value):
                    days = value(match)
                    logger.debug(f"Normalized availability: {availability} → {days} days")
                    return days
                elif isinstance(value, int):
                    logger.debug(f"Normalized availability: {availability} → {value} days")
                    return value
        
        return None

    @classmethod
    def normalize_candidate_data(cls, candidate_data: dict) -> dict:
        """
        Apply all normalization rules to candidate data.
        
        Args:
            candidate_data: Raw candidate data dict
        
        Returns:
            Normalized candidate data dict
        """
        # Normalize skills
        if candidate_data.get("skills"):
            candidate_data["skills"] = cls.normalize_skills(candidate_data["skills"])
        
        if candidate_data.get("technical_skills"):
            candidate_data["technical_skills"] = cls.normalize_skills(candidate_data["technical_skills"])
        
        # Soft skills don't need technical normalization
        
        # Normalize roles
        if candidate_data.get("current_role"):
            candidate_data["current_role"] = cls.normalize_role(candidate_data["current_role"])
        
        if candidate_data.get("roles_played"):
            candidate_data["roles_played"] = cls.normalize_roles(candidate_data["roles_played"])
        
        # Normalize location
        if candidate_data.get("location"):
            candidate_data["location"] = cls.normalize_location(candidate_data["location"])
        
        # Normalize availability days
        if candidate_data.get("availability") and not candidate_data.get("availability_days"):
            candidate_data["availability_days"] = cls.normalize_availability_days(candidate_data["availability"])
        
        logger.info("Applied data normalization to candidate")
        return candidate_data
