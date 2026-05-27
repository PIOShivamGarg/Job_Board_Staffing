import logging
import httpx
import base64
from urllib.parse import quote
from typing import List, Dict, Optional
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class IMSService:
    """Service to interact with IMS (Interview Management System) API"""

    def __init__(self):
        self.base_url = settings.ims_api_base_url
        self.bearer_token = settings.ims_bearer_token
        self.headers = {
            "accept": "*/*",
            "Authorization": f"Bearer {self.bearer_token}",
            "Content-Type": "application/json"
        }

    async def fetch_candidates(self, page: int = 1, per_page: int = 10) -> List[Dict]:
        """
        Fetch candidates from IMS API with pagination.
        
        Args:
            page: Page number (default: 1)
            per_page: Number of records per page (default: 10)
            
        Returns:
            List of candidate dictionaries
        """
        url = f"{self.base_url}/Candidate?page={page}&per_page={per_page}"
        
        payload = {
            "createdBy": None,
            "minExp": 0,
            "maxExp": 0,
            "notice": 0,
            "jobPostId": 0,
            "jobCategoryId": 0,
            "name": None,
            "email": None,
            "contactNumber": None,
            "createdStartDate": None,
            "createdEndDate": None,
            "status": None,
            "joinSubStatus": 0,
            "recruiterId": 0,
            "skills": None,
            "page": page,
            "perPage": per_page,
            "doiStartDate": None,
            "doiEndDate": None,
            "clientIds": None,
            "interviewType": None,
            "interviewerId": 0,
            "jobReopened": False,
            "interviewResult": None,
            "resultPending": False,
            "excludeCancelled": False,
            "showFutureInterviewsOnly": False
        }

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(url, json=payload, headers=self.headers)
                response.raise_for_status()
                candidates = response.json()
                logger.info(f"Fetched {len(candidates)} candidates from IMS API")
                return candidates
        except httpx.HTTPError as e:
            logger.error(f"Failed to fetch candidates from IMS: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error fetching candidates: {e}")
            raise

    async def download_resume(self, resume_value: str, candidate_name: str, candidate_id: int) -> Optional[Dict]:
        """
        Download or decode resume based on the format.
        
        Args:
            resume_value: Resume value from IMS API (file path, base64, or null)
            candidate_name: Candidate name for filename generation
            candidate_id: Candidate ID for filename generation
            
        Returns:
            Dictionary with 'filename' and 'content' (bytes), or None if no resume
        """
        if not resume_value:
            logger.debug(f"No resume for candidate {candidate_name} (ID: {candidate_id})")
            return None

        # Check if it's base64 encoded PDF
        if resume_value.startswith("JVBERi0"):
            try:
                content = base64.b64decode(resume_value)
                # Generate filename from candidate info
                safe_name = "".join(c if c.isalnum() else "_" for c in candidate_name)
                filename = f"{candidate_id}_{safe_name}_Resume.pdf"
                logger.info(f"Decoded base64 resume for {candidate_name}")
                return {"filename": filename, "content": content}
            except Exception as e:
                logger.error(f"Failed to decode base64 resume for {candidate_name}: {e}")
                return None

        # Otherwise, it's a file path - download from IMS
        try:
            # URL encode the file path
            encoded_path = quote(resume_value)
            download_url = f"{self.base_url}/file/resume?filename={encoded_path}"
            
            async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
                response = await client.get(download_url, headers=self.headers)
                response.raise_for_status()
                
                # Extract filename from the path
                filename = resume_value.split("/")[-1]
                
                logger.info(f"Downloaded resume for {candidate_name}: {filename}")
                return {"filename": filename, "content": response.content}
                
        except httpx.HTTPError as e:
            logger.error(f"Failed to download resume for {candidate_name} from {download_url}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error downloading resume: {e}")
            return None

    async def get_resumes(self, page: int = 1, per_page: int = 10) -> List[Dict]:
        """
        Fetch candidates and download their resumes.
        
        Returns:
            List of dictionaries with candidate info and resume content
        """
        candidates = await self.fetch_candidates(page, per_page)
        resumes = []

        for candidate in candidates:
            resume_value = candidate.get("resume")
            candidate_name = candidate.get("name", "Unknown")
            candidate_id = candidate.get("candidateId", 0)
            
            resume_data = await self.download_resume(resume_value, candidate_name, candidate_id)
            
            if resume_data:
                resumes.append({
                    "filename": resume_data["filename"],
                    "content": resume_data["content"],
                    "candidate_id": candidate_id,
                    "candidate_name": candidate_name,
                    "email": candidate.get("email"),
                    "phone": candidate.get("contactNumber"),
                })

        logger.info(f"Successfully processed {len(resumes)} resumes from {len(candidates)} candidates")
        return resumes
