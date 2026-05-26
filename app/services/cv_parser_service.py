import io
import json
import hashlib
import logging
import zipfile
import xml.etree.ElementTree as ET
from typing import Optional

from openai import AzureOpenAI
import pypdf

from app.core.config import get_settings
from app.models.schemas import CandidateBase
from app.services.normalization_service import NormalizationService

logger = logging.getLogger(__name__)
settings = get_settings()


# ── Azure OpenAI client (sync SDK is fine here) ─────────────────────────────
_openai_client = AzureOpenAI(
    azure_endpoint=settings.azure_openai_endpoint,
    api_key=settings.azure_openai_api_key,
    api_version=settings.azure_openai_api_version,
)


EXTRACTION_SYSTEM_PROMPT = """
You are an expert HR data extraction assistant.
Given the raw text of a resume/CV, extract structured information and return ONLY valid JSON.

Return this exact JSON structure (use null for missing fields):
{
  "full_name": "string or null",
  "email": "string or null",
  "phone": "string or null",
  "skills": ["list of all skills mentioned"],
  "technical_skills": ["top 3-5 core technical skills like programming languages, frameworks, tools"],
  "soft_skills": ["soft skills like communication, leadership, teamwork, problem-solving"],
  "total_experience_years": number or null,
  "seniority": "Junior | Mid | Senior | Lead | null",
  "current_role": "string or null",
  "roles_played": ["list of job titles held"],
  "domains": ["industry domains e.g. Healthcare, Retail, Finance"],
  "location": "City, Country or null",
  "availability": "Immediate | 2 weeks | 1 month | string or null",
  "availability_days": number or null,
  "technical_score": null,
  "communication_score": null,
  "hiring_decision": null
}

Rules:
- Normalize skills: ReactJS → React, NodeJS → Node.js, etc.
- availability_days: Immediate=0, 2 weeks=14, 1 month=30
- seniority: infer from years of experience if not stated (0-2=Junior, 3-6=Mid, 7+=Senior)
- Return ONLY the JSON object, no markdown, no explanation.
"""


class CVParserService:
    """Extracts raw text from PDF/DOCX and uses Azure OpenAI to parse structured candidate data."""

    # ── Text extraction ──────────────────────────────────────────────────────

    def extract_text_from_pdf(self, file_bytes: bytes) -> str:
        reader = pypdf.PdfReader(io.BytesIO(file_bytes))
        text = ""
        for page in reader.pages:
            text += page.extract_text() or ""
        return text.strip()

    def extract_text_from_docx(self, file_bytes: bytes) -> str:
        """
        Extract text from DOCX file using zipfile and XML parsing.
        More reliable than python-docx for various DOCX formats.
        """
        try:
            namespace = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
            text_parts = []
            
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as docx:
                # Read the main document XML
                xml_content = docx.read('word/document.xml')
                tree = ET.XML(xml_content)
                
                # Extract text from all paragraph elements
                for paragraph in tree.iter(namespace + 'p'):
                    texts = [node.text for node in paragraph.iter(namespace + 't') if node.text]
                    if texts:
                        text_parts.append(''.join(texts))
            
            return '\n'.join(text_parts).strip()
        except Exception as e:
            logger.error(f"Error extracting text from DOCX: {e}")
            return ""

    def extract_text(self, file_bytes: bytes, file_name: str) -> str:
        name_lower = file_name.lower()
        if name_lower.endswith(".pdf"):
            return self.extract_text_from_pdf(file_bytes)
        elif name_lower.endswith((".docx", ".doc")):
            return self.extract_text_from_docx(file_bytes)
        else:
            raise ValueError(f"Unsupported file type: {file_name}")

    # ── LLM extraction ───────────────────────────────────────────────────────

    def parse_candidate_from_text(self, raw_text: str) -> dict:
        """Send raw CV text to Azure OpenAI and get structured candidate JSON back."""
        # Truncate to ~6000 chars to stay within token limits safely
        truncated = raw_text[:6000]

        response = _openai_client.chat.completions.create(
            model=settings.azure_openai_chat_deployment,
            messages=[
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": f"Extract candidate info from this CV:\n\n{truncated}"},
            ],
            temperature=0,
            max_tokens=1000,
        )

        content = response.choices[0].message.content.strip()

        # Strip markdown fences if present
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        content = content.strip()

        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM JSON response: {e}\nRaw: {content}")
            return {}

    # ── Main method ──────────────────────────────────────────────────────────

    def process(
        self,
        file_bytes: bytes,
        file_name: str,
        file_url: str = "",
        source: str = "SharePoint",
    ) -> Optional[CandidateBase]:
        """Full pipeline: extract text → parse with LLM → return CandidateBase."""
        try:
            raw_text = self.extract_text(file_bytes, file_name)
            if not raw_text:
                logger.warning(f"No text extracted from {file_name}")
                return None

            parsed = self.parse_candidate_from_text(raw_text)
            if not parsed:
                return None

            # Apply normalization to parsed data
            normalized = NormalizationService.normalize_candidate_data(parsed)

            candidate = CandidateBase(
                **{k: v for k, v in normalized.items() if v is not None},
                source=source,
                source_file_name=file_name,
                source_file_url=file_url,
            )
            # Attach raw text so we can store it
            candidate.__dict__["raw_text"] = raw_text
            return candidate

        except Exception as e:
            logger.error(f"Error processing {file_name}: {e}")
            return None

    @staticmethod
    def generate_candidate_id(file_name: str) -> str:
        """Deterministic ID from file name — allows idempotent re-ingestion."""
        return hashlib.sha256(file_name.encode()).hexdigest()[:32]