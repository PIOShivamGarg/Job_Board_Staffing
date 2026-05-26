from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Azure OpenAI
    azure_openai_endpoint: str
    azure_openai_api_key: str
    azure_openai_api_version: str = "2024-02-01"
    azure_openai_chat_deployment: str
    azure_openai_embedding_deployment: str

    # Azure AI Search (OPTIONAL - for Phase 2)
    azure_search_endpoint: str = ""
    azure_search_api_key: str = ""
    azure_search_index_name: str = "candidates-index"

    # SharePoint / Graph (OPTIONAL - can use local files for testing)
    sharepoint_tenant_id: str = ""
    sharepoint_client_id: str = ""
    sharepoint_client_secret: str = ""
    sharepoint_site_id: str = ""
    sharepoint_drive_id: str = ""
    sharepoint_folder_path: str = "/Input_Resumes"
    sharepoint_archive_folder_path: str = "/Truth_Source"
    
    # Microsoft Teams (OPTIONAL - for Teams channel ingestion)
    teams_tenant_id: str = ""
    teams_client_id: str = ""
    teams_client_secret: str = ""
    teams_team_id: str = ""  # The Team ID containing hiring channels
    teams_channel_id: str = ""  # The channel ID to monitor (e.g., US Hiring Channel)
    teams_days_back: int = 30  # How many days back to search for CVs
    
    # Local file ingestion (for testing without SharePoint)
    local_cv_folder: str = "./local_cvs"

    # SQLite
    sqlite_db_path: str = "./staffing.db"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()