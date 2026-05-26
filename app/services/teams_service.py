"""
Microsoft Teams Service
Handles communication with Microsoft Teams via Microsoft Graph API.
"""

import httpx
import msal
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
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
            cutoff = datetime.utcnow() - timedelta(days=days_back)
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
            List of attachment metadata dicts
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
            
            if content_type == "reference" and name.lower().endswith((".pdf", ".docx", ".doc")):
                file_attachments.append(att)
        
        logger.info(f"Found {len(file_attachments)} CV attachments in message {message_id}")
        return file_attachments

    # ── Download File from Teams ─────────────────────────────────────────────

    async def download_file_from_teams(self, content_url: str) -> bytes:
        """
        Download a file from Teams using its content URL.
        
        Args:
            content_url: The download URL for the file
        
        Returns:
            File bytes
        """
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
                            "message_id": message_id,
                            "created_date": message.get("createdDateTime", ""),
                            "from": message.get("from", {}).get("user", {}).get("displayName", "Unknown"),
                        })
            
            except Exception as e:
                logger.warning(f"Error getting attachments for message {message_id}: {e}")
                continue
        
        logger.info(f"Found {len(cv_files)} CV files in Teams channel (last {days_back} days)")
        return cv_files
