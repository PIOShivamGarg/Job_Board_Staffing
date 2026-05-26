import json
import logging
from typing import List, Tuple

from openai import AzureOpenAI

from app.core.config import get_settings
from app.models.schemas import MatchedCandidate, CandidateOut

logger = logging.getLogger(__name__)
settings = get_settings()

_openai_client = AzureOpenAI(
    azure_endpoint=settings.azure_openai_endpoint,
    api_key=settings.azure_openai_api_key,
    api_version=settings.azure_openai_api_version,
)

# Scoring weights (must sum to 1.0)
WEIGHTS = {
    "skill_match": 0.35,
    "role_fit": 0.20,
    "experience": 0.15,
    "availability": 0.10,
    "location": 0.10,
    "interview_score": 0.05,
    "domain_fit": 0.05,
}

QUERY_PARSE_PROMPT = """
You are an HR assistant. Parse the staffing query below and extract:
- required_skills: list of skills needed
- role: job role/title if mentioned
- experience_years: minimum years required (number or null)
- availability_days: maximum availability days acceptable (number or null)
- location: preferred location or null
- domains: industry domains if mentioned

Return ONLY valid JSON, no explanation.
"""


class MatchingEngine:

    # ── Query parsing ────────────────────────────────────────────────────────

    def parse_query(self, query: str) -> dict:
        """Use LLM to extract structured requirements from a natural language query."""
        response = _openai_client.chat.completions.create(
            model=settings.azure_openai_chat_deployment,
            messages=[
                {"role": "system", "content": QUERY_PARSE_PROMPT},
                {"role": "user", "content": query},
            ],
            temperature=0,
            max_tokens=300,
        )
        content = response.choices[0].message.content.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        try:
            return json.loads(content.strip())
        except Exception:
            return {"required_skills": [], "role": None, "experience_years": None,
                    "availability_days": None, "location": None, "domains": []}

    # ── Scoring ──────────────────────────────────────────────────────────────

    def _skill_score(self, required: List[str], candidate_skills: List[str]) -> Tuple[float, List[str], List[str]]:
        if not required:
            return 1.0, [], []
        req_lower = [s.lower() for s in required]
        cand_lower = [s.lower() for s in candidate_skills]
        matched = [r for r in req_lower if any(r in c or c in r for c in cand_lower)]
        missing = [r for r in req_lower if r not in matched]
        score = len(matched) / len(req_lower)
        return score, [required[req_lower.index(m)] for m in matched], missing

    def _availability_score(self, required_days: float | None, candidate_days: float | None) -> float:
        if required_days is None or candidate_days is None:
            return 0.5  # neutral
        if candidate_days <= required_days:
            return 1.0
        elif candidate_days <= required_days * 1.5:
            return 0.5
        return 0.0

    def _experience_score(self, required_years: float | None, candidate_years: float | None) -> float:
        if required_years is None or candidate_years is None:
            return 0.5
        if candidate_years >= required_years:
            return 1.0
        elif candidate_years >= required_years * 0.7:
            return 0.6
        return 0.2

    def _role_score(self, required_role: str | None, candidate_role: str | None) -> float:
        if not required_role or not candidate_role:
            return 0.5
        req = required_role.lower()
        cand = candidate_role.lower()
        if req in cand or cand in req:
            return 1.0
        # Fuzzy: check word overlap
        req_words = set(req.split())
        cand_words = set(cand.split())
        overlap = req_words & cand_words
        return min(len(overlap) / max(len(req_words), 1), 1.0)

    def score_candidate(self, requirements: dict, candidate: dict) -> Tuple[float, List[str], List[str]]:
        candidate_skills = [s.strip() for s in (candidate.get("skills_text") or "").split(",") if s.strip()]

        skill_score, matched_skills, missing_skills = self._skill_score(
            requirements.get("required_skills", []),
            candidate_skills,
        )
        role_score = self._role_score(requirements.get("role"), candidate.get("current_role"))
        exp_score = self._experience_score(requirements.get("experience_years"), candidate.get("total_experience_years"))
        avail_score = self._availability_score(requirements.get("availability_days"), candidate.get("availability_days"))

        # Location: simple match
        req_loc = (requirements.get("location") or "").lower()
        cand_loc = (candidate.get("location") or "").lower()
        loc_score = 1.0 if (not req_loc or req_loc in cand_loc) else 0.3

        total = (
            skill_score * WEIGHTS["skill_match"] +
            role_score * WEIGHTS["role_fit"] +
            exp_score * WEIGHTS["experience"] +
            avail_score * WEIGHTS["availability"] +
            loc_score * WEIGHTS["location"] +
            0.5 * WEIGHTS["interview_score"] +   # neutral for now
            0.5 * WEIGHTS["domain_fit"]           # neutral for now
        )

        return round(total * 100, 1), matched_skills, missing_skills

    # ── Classification ───────────────────────────────────────────────────────

    @staticmethod
    def classify(score: float) -> str:
        if score >= 80:
            return "Direct Match"
        elif score >= 60:
            return "Near Match"
        return "Adjacent Match"

    # ── Explanation ──────────────────────────────────────────────────────────

    def generate_explanation(self, candidate: dict, matched_skills: List[str], score: float) -> str:
        name = candidate.get("full_name") or "Candidate"
        role = candidate.get("current_role") or "professional"
        avail = candidate.get("availability") or "availability unknown"
        exp = candidate.get("total_experience_years")
        exp_str = f"{exp} years of experience" if exp else ""
        skills_str = ", ".join(matched_skills[:5]) if matched_skills else "some relevant skills"
        return f"{name} is a {role} with {exp_str}. Strong in {skills_str}. Available: {avail}. Match score: {score}%."

    # ── Main ─────────────────────────────────────────────────────────────────

    def rank_candidates(self, query: str, raw_results: List[dict]) -> List[MatchedCandidate]:
        requirements = self.parse_query(query)
        ranked = []

        for r in raw_results:
            score, matched, missing = self.score_candidate(requirements, r)
            match_type = self.classify(score)
            explanation = self.generate_explanation(r, matched, score)

            candidate_out = CandidateOut(
                id=r.get("id", ""),
                full_name=r.get("full_name"),
                email=r.get("email"),
                skills=[s.strip() for s in (r.get("skills_text") or "").split(",") if s.strip()],
                current_role=r.get("current_role"),
                seniority=r.get("seniority"),
                location=r.get("location"),
                availability=r.get("availability"),
                availability_days=r.get("availability_days"),
                total_experience_years=r.get("total_experience_years"),
                source=r.get("source"),
                source_file_url=r.get("source_file_url"),
            )

            ranked.append(MatchedCandidate(
                candidate=candidate_out,
                match_score=score,
                match_type=match_type,
                matched_skills=matched,
                missing_skills=missing,
                explanation=explanation,
            ))

        return sorted(ranked, key=lambda x: x.match_score, reverse=True)