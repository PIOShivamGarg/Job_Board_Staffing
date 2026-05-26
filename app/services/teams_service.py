"""
Microsoft Teams Service
Handles communication with Microsoft Teams via Microsoft Graph API.
"""

import httpx
import msal
import logging
from typing import List, Dict, Any
from datetime import datetime, timedelta, timezone
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class TeamsService:
    """
    Handles all communication with Microsoft Teams via Microsoft Graph API.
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
            client_id=settings.teams_client_id,
            client_credential=settings.teams_client_secret,
            authority=f"https://login.microsoftonline.com/{settings.teams_tenant_id}",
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

    # ── List Teams Channels ──────────────────────────────────────────────────

    async def list_channels(self, team_id: str) -> List[Dict[str, Any]]:
        """
        List all channels in a specific Team.
        
        Args:
            team_id: The ID of the Microsoft Team
        
        Returns:
            List of channel metadata dicts
        """
        url = f"{self.GRAPH_BASE}/teams/{team_id}/channels"
        
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
        
        channels = data.get("value", [])
        logger.info(f"Found {len(channels)} channels in team {team_id}")
        return channels

    # ── List Messages in Channel ─────────────────────────────────────────────

    async def list_channel_messages(
        self, 
        team_id: str, 
        channel_id: str,
        days_back: int = 30
    ) -> List[Dict[str, Any]]:
        """
        List recent messages in a Teams channel.
        
        Args:
            team_id: The ID of the Microsoft Team
            channel_id: The ID of the channel
            days_back: How many days back to fetch messages (default: 30)
        
        Returns:
            List of message dicts
        """
        url = f"{self.GRAPH_BASE}/teams/{team_id}/channels/{channel_id}/messages"
        
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
        
        messages = data.get("value", [])
        
        # Filter by date if needed
        if days_back:
            cutoff = datetime.now(timezone.utc) - timedelta(days=days_back)
            messages = [
                msg for msg in messages
                if datetime.fromisoformat(msg.get("createdDateTime", "").replace("Z", "+00:00")) > cutoff
            ]
        
        logger.info(f"Found {len(messages)} messages in channel {channel_id} (last {days_back} days)")
        return messages

    # ── List Attachments in Message ──────────────────────────────────────────

    async def list_message_attachments(
        self,
        team_id: str,
        channel_id: str,
        message_id: str
    ) -> List[Dict[str, Any]]:
        """
        List attachments in a specific message.
        
        Args:
            team_id: The ID of the Microsoft Team
            channel_id: The ID of the channel
            message_id: The ID of the message
        
        Returns:
            List of attachment metadata dicts with Graph API download URLs
        """
        url = f"{self.GRAPH_BASE}/teams/{team_id}/channels/{channel_id}/messages/{message_id}"
        
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
        
        attachments = data.get("attachments", [])
        
        # Filter for file attachments (PDFs, DOCX)
        file_attachments = []
        for att in attachments:
            content_type = att.get("contentType", "")
            name = att.get("name", "")
            content_url = att.get("contentUrl", "")
            
            if content_type == "reference" and name.lower().endswith((".pdf", ".docx", ".doc")):
                # For SharePoint files, convert the SharePoint URL to Graph API download URL
                # contentUrl format: https://domain.sharepoint.com/sites/site/library/file.pdf
                # We need to use Graph API to download it properly
                
                # Extract the web URL and create a proper download structure
                att_data = {
                    "name": name,
                    "contentUrl": content_url,
                    "contentType": content_type,
                }
                file_attachments.append(att_data)
        
        logger.info(f"Found {len(file_attachments)} CV attachments in message {message_id}")
        return file_attachments

    # ── Download File from SharePoint URL via Graph API ─────────────────────

    async def download_file_from_sharepoint_url(self, sharepoint_url: str, file_name: str, team_id: str) -> bytes:
        """
        Download a file from SharePoint using Graph API.
        Parse the SharePoint URL to extract site and file path.
        
        Args:
            sharepoint_url: SharePoint URL from Teams attachment
            file_name: Name of the file
            team_id: The Team ID (used as fallback)
        
        Returns:
            File bytes
        """
        try:
            import urllib.parse
            
            logger.info(f"Attempting to download from SharePoint URL: {sharepoint_url}")
            
            async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
                # Parse SharePoint URL to extract domain, site, and file path
                # Example: https://tenant.sharepoint.com/sites/SiteName/Shared%20Documents/file.pdf
                
                decoded_url = urllib.parse.unquote(sharepoint_url)
                
                # Extract components
                if "sharepoint.com/sites/" in decoded_url:
                    # Extract domain and site name
                    parts = decoded_url.split("sharepoint.com/sites/")
                    domain = parts[0] + "sharepoint.com"
                    remainder = parts[1]
                    
                    # Extract site name (everything before next /)
                    site_parts = remainder.split("/", 1)
                    site_name = site_parts[0]
                    
                    # Get the site using Graph API
                    # Format: /sites/{hostname}:/sites/{site-name}
                    hostname = domain.replace("https://", "").replace("http://", "")
                    site_url = f"{self.GRAPH_BASE}/sites/{hostname}:/sites/{site_name}"
                    
                    logger.info(f"Getting SharePoint site: {site_url}")
                    
                    resp = await client.get(site_url, headers=self._headers())
                    resp.raise_for_status()
                    site_data = resp.json()
                    site_id = site_data.get("id")
                    
                    if not site_id:
                        raise ValueError(f"Could not get site ID for {site_name}")
                    
                    logger.info(f"Got site ID: {site_id}")
                    
                    # Get the default drive for this site
                    drive_url = f"{self.GRAPH_BASE}/sites/{site_id}/drive"
                    
                    resp = await client.get(drive_url, headers=self._headers())
                    resp.raise_for_status()
                    drive_data = resp.json()
                    drive_id = drive_data.get("id")
                    
                    if not drive_id:
                        raise ValueError("Could not get drive ID for site")
                    
                    logger.info(f"Got drive ID: {drive_id}")
                    
                    # Extract file path from URL
                    if "/Shared Documents/" in decoded_url:
                        file_path = decoded_url.split("/Shared Documents/")[1]
                    elif "/Shared%20Documents/" in sharepoint_url:
                        file_path = sharepoint_url.split("/Shared%20Documents/")[1]
                        file_path = urllib.parse.unquote(file_path)
                    else:
                        # Try just using the filename
                        file_path = file_name
                    
                    # Remove query parameters
                    file_path = file_path.split('?')[0]
                    
                    logger.info(f"Trying to get file at path: {file_path}")
                    
                    # Try to get the file by path
                    encoded_path = urllib.parse.quote(file_path)
                    file_url = f"{self.GRAPH_BASE}/drives/{drive_id}/root:/{encoded_path}"
                    
                    resp = await client.get(file_url, headers=self._headers())
                    
                    if resp.status_code == 200:
                        file_item = resp.json()
                        item_id = file_item.get("id")
                        
                        logger.info(f"Found file with ID: {item_id}")
                        
                        # Download the file content
                        download_url = f"{self.GRAPH_BASE}/drives/{drive_id}/items/{item_id}/content"
                        
                        resp = await client.get(download_url, headers=self._headers())
                        resp.raise_for_status()
                        
                        logger.info(f"✅ Downloaded {file_name} from SharePoint via Graph API")
                        return resp.content
                    else:
                        raise ValueError(f"File not found at path: {file_path} (Status: {resp.status_code})")
                else:
                    raise ValueError(f"Unsupported SharePoint URL format: {sharepoint_url}")
                
        except Exception as e:
            logger.error(f"Failed to download {file_name} from SharePoint via Graph API: {e}")
            raise

    # ── Download File from Teams ─────────────────────────────────────────────

    async def download_file_from_teams(self, content_url: str, file_name: str, team_id: str) -> bytes:
        """
        Download a file from Teams/SharePoint using its content URL.
        
        Args:
            content_url: The download URL for the file (SharePoint URL from Teams)
            file_name: Name of the file
            team_id: The Team ID
        
        Returns:
            File bytes
        """
        # For SharePoint URLs from Teams, use the Graph API method
        if "sharepoint.com" in content_url:
            return await self.download_file_from_sharepoint_url(content_url, file_name, team_id)
        else:
            # For other URLs, try direct download with auth
            async with httpx.AsyncClient(timeout=120) as client:
                resp = await client.get(content_url, headers=self._headers())
                resp.raise_for_status()
                return resp.content

    # ── Get CV Files from Teams Channel ──────────────────────────────────────

    async def get_cv_files_from_channel(
        self,
        team_id: str,
        channel_id: str,
        days_back: int = 30
    ) -> List[Dict[str, Any]]:
        """
        Get all CV files (PDF/DOCX) from a Teams channel.
        
        Args:
            team_id: The ID of the Microsoft Team
            channel_id: The ID of the channel (e.g., hiring channel)
            days_back: How many days back to search (default: 30)
        
        Returns:
            List of CV file metadata with download URLs
        """
        cv_files = []
        
        # Get all messages in the channel
        messages = await self.list_channel_messages(team_id, channel_id, days_back)
        
        # For each message, check for attachments
        for message in messages:
            message_id = message.get("id")
            
            try:
                attachments = await self.list_message_attachments(team_id, channel_id, message_id)
                
                for att in attachments:
                    # Extract file info
                    file_name = att.get("name", "")
                    content_url = att.get("contentUrl", "")
                    
                    if content_url and file_name:
                        cv_files.append({
                            "name": file_name,
                            "content_url": content_url,
                            "team_id": team_id,
                            "message_id": message_id,
                            "created_date": message.get("createdDateTime", ""),
                            "from": message.get("from", {}).get("user", {}).get("displayName", "Unknown"),
                        })
            
            except Exception as e:
                logger.warning(f"Error getting attachments for message {message_id}: {e}")
                continue
        
        logger.info(f"Found {len(cv_files)} CV files in Teams channel (last {days_back} days)")
        return cv_files
