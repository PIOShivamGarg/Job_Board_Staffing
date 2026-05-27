import httpx
import msal
import logging
from typing import List, Dict, Any
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class SharePointService:
    """
    Handles all communication with SharePoint via Microsoft Graph API.
    Uses MSAL client credentials flow (app-only auth).
    """

    GRAPH_BASE = "https://graph.microsoft.com/v1.0"
    SCOPES = ["https://graph.microsoft.com/.default"]

    def __init__(self):
        self._token: str | None = None

    # ── Auth ────────────────────────────────────────────────────────────────

    def _get_token(self) -> str:
        """Acquire an app-only access token via MSAL."""
        app = msal.ConfidentialClientApplication(
            client_id=settings.sharepoint_client_id,
            client_credential=settings.sharepoint_client_secret,
            authority=f"https://login.microsoftonline.com/{settings.sharepoint_tenant_id}",
        )
        result = app.acquire_token_for_client(scopes=self.SCOPES)
        if "access_token" not in result:
            raise RuntimeError(f"MSAL auth failed: {result.get('error_description')}")
        return result["access_token"]

    def _headers(self) -> Dict[str, str]:
        if not self._token:
            self._token = self._get_token()
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
        }

    # ── List files ──────────────────────────────────────────────────────────

    async def list_cv_files(self) -> List[Dict[str, Any]]:
        """
        List all PDF/DOCX files inside the configured SharePoint folder.
        Returns a list of file metadata dicts.
        """
        folder_path = settings.sharepoint_folder_path.strip("/")
        url = (
            f"{self.GRAPH_BASE}/sites/{settings.sharepoint_site_id}"
            f"/drives/{settings.sharepoint_drive_id}"
            f"/root:/{folder_path}:/children"
        )

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()

        files = []
        for item in data.get("value", []):
            name: str = item.get("name", "")
            if name.lower().endswith((".pdf", ".docx", ".doc")):
                files.append({
                    "id": item["id"],
                    "name": name,
                    "size": item.get("size", 0),
                    "web_url": item.get("webUrl", ""),
                    "download_url": item.get("@microsoft.graph.downloadUrl", ""),
                    "last_modified": item.get("lastModifiedDateTime", ""),
                })

        logger.info(f"Found {len(files)} CV files in SharePoint folder /{folder_path}")
        return files

    # ── Download file ────────────────────────────────────────────────────────

    async def download_file(self, download_url: str) -> bytes:
        """Download raw bytes of a file using its pre-signed download URL."""
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.get(download_url)
            resp.raise_for_status()
            return resp.content

    # ── Upload file ──────────────────────────────────────────────────────────

    async def upload_file_to_archive(self, file_bytes: bytes, file_name: str, source: str) -> str | None:
        """
        Upload a CV file to the central SharePoint archive folder.
        Organizes files by source: /All_CVs/{source}/{file_name}
        
        Args:
            file_bytes: Raw file content
            file_name: Name of the file
            source: Source type (SharePoint, Teams, IMS, Upload, LocalFolder, etc.)
        
        Returns:
            SharePoint web URL if upload successful, None otherwise
        """
        try:
            archive_folder = settings.sharepoint_archive_folder_path.strip("/")
            destination_path = f"{archive_folder}/{source}/{file_name}"
            
            # Upload URL
            url = (
                f"{self.GRAPH_BASE}/sites/{settings.sharepoint_site_id}"
                f"/drives/{settings.sharepoint_drive_id}"
                f"/root:/{destination_path}:/content"
            )
            
            # Upload the file
            async with httpx.AsyncClient(timeout=120) as client:
                resp = await client.put(
                    url,
                    headers={
                        "Authorization": f"Bearer {self._token or self._get_token()}",
                        "Content-Type": "application/octet-stream",
                    },
                    content=file_bytes,
                )
                
                if resp.status_code in (200, 201):
                    # Extract webUrl from response
                    response_data = resp.json()
                    web_url = response_data.get("webUrl", "")
                    logger.info(f"Uploaded {file_name} to SharePoint: {web_url}")
                    return web_url
                else:
                    logger.error(f"Failed to upload {file_name}: {resp.status_code} - {resp.text}")
                    return None
                    
        except Exception as e:
            logger.error(f"Error uploading {file_name} to SharePoint archive: {e}")
            return None