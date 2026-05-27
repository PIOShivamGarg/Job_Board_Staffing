import logging
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.config import get_settings
from app.models.schemas import CandidateOut, IngestResponse
from app.repositories.candidate_repository import CandidateRepository
from app.services.sharepoint_service import SharePointService
from app.services.teams_service import TeamsService
from app.services.ims_service import IMSService
from app.services.cv_parser_service import CVParserService
from app.services.search_service import AzureSearchService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ingest", tags=["Ingestion"])
settings = get_settings()


@router.post("", response_model=IngestResponse)
async def ingest_from_sharepoint(db: AsyncSession = Depends(get_db)):
    """
    Fetch all CV files from SharePoint, parse them, store in SQLite, and index in Azure AI Search.
    """
    logger.info("Starting SharePoint ingestion...")
    
    sharepoint_service = SharePointService()
    cv_parser = CVParserService()
    search_service = AzureSearchService()
    
    try:
        # 1. List all CV files from SharePoint
        files = await sharepoint_service.list_cv_files()
        logger.info(f"Found {len(files)} CV files in SharePoint")
        
        if not files:
            return IngestResponse(
                message="No CV files found in SharePoint folder",
                files_found=0,
                files_processed=0,
                failed=[]
            )
        
        processed = 0
        failed_files = []
        
        # 2. Process each file
        for file_info in files:
            try:
                file_name = file_info["name"]
                download_url = file_info["download_url"]
                web_url = file_info["web_url"]
                
                # Generate deterministic ID
                candidate_id = cv_parser.generate_candidate_id(file_name)
                
                # Skip if already exists
                if await CandidateRepository.exists(db, candidate_id):
                    logger.info(f"Candidate {candidate_id} already exists, skipping")
                    continue
                
                # Download file
                file_bytes = await sharepoint_service.download_file(download_url)
                
                # Parse CV
                candidate_data = cv_parser.process(
                    file_bytes=file_bytes,
                    file_name=file_name,
                    file_url=web_url,
                    source="SharePoint"
                )
                
                if not candidate_data:
                    logger.warning(f"Failed to parse {file_name}")
                    failed_files.append(file_name)
                    continue
                
                # Extract raw_text from candidate_data
                raw_text = candidate_data.__dict__.get("raw_text", "")
                
                # Save to database
                candidate = await CandidateRepository.create(
                    db=db,
                    candidate_data=candidate_data,
                    candidate_id=candidate_id,
                    raw_text=raw_text
                )
                
                # Index in Azure AI Search (OPTIONAL - only if configured)
                if settings.azure_search_endpoint and settings.azure_search_api_key:
                    try:
                        index_success = search_service.upsert_candidate(candidate)
                        if index_success:
                            await CandidateRepository.update_indexed_status(db, candidate_id, "yes")
                            logger.info(f"Successfully indexed {file_name}")
                        else:
                            await CandidateRepository.update_indexed_status(db, candidate_id, "failed")
                            logger.warning(f"Failed to index {file_name}")
                    except Exception as e:
                        logger.warning(f"Indexing skipped for {file_name}: {e}")
                        await CandidateRepository.update_indexed_status(db, candidate_id, "skipped")
                else:
                    logger.debug(f"Azure AI Search not configured - skipping indexing for {file_name}")
                    await CandidateRepository.update_indexed_status(db, candidate_id, "not_required")
                
                # Upload to central SharePoint archive folder (organized by source)
                try:
                    await sharepoint_service.upload_file_to_archive(
                        file_bytes=file_bytes,
                        file_name=file_name,
                        source="SharePoint"
                    )
                except Exception as e:
                    logger.warning(f"Failed to upload {file_name} to SharePoint archive: {e}")
                
                processed += 1
                
            except Exception as e:
                logger.error(f"Error processing {file_info.get('name', 'unknown')}: {e}")
                failed_files.append(file_info.get('name', 'unknown'))
        
        return IngestResponse(
            message=f"Ingestion complete. Processed {processed}/{len(files)} files.",
            files_found=len(files),
            files_processed=processed,
            failed=failed_files
        )
        
    except Exception as e:
        logger.error(f"Ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {str(e)}")


@router.post("/teams", response_model=IngestResponse)
async def ingest_from_teams(db: AsyncSession = Depends(get_db)):
    """
    Fetch CV files from Microsoft Teams channel, parse them, store in SQLite, and upload to SharePoint archive.
    """
    logger.info("Starting Teams ingestion...")
    
    # Validate Teams configuration
    if not settings.teams_client_id or not settings.teams_client_secret:
        raise HTTPException(
            status_code=400,
            detail="Teams integration not configured. Please set TEAMS_CLIENT_ID and TEAMS_CLIENT_SECRET in .env"
        )
    
    if not settings.teams_team_id or not settings.teams_channel_id:
        raise HTTPException(
            status_code=400,
            detail="Teams team/channel not configured. Please set TEAMS_TEAM_ID and TEAMS_CHANNEL_ID in .env"
        )
    
    teams_service = TeamsService()
    cv_parser = CVParserService()
    search_service = AzureSearchService() if settings.azure_search_endpoint else None
    
    try:
        # 1. Get all CV files from Teams channel
        cv_files = await teams_service.get_cv_files_from_channel(
            team_id=settings.teams_team_id,
            channel_id=settings.teams_channel_id,
            days_back=settings.teams_days_back
        )
        
        logger.info(f"Found {len(cv_files)} CV files in Teams channel")
        
        if not cv_files:
            return IngestResponse(
                message="No CV files found in Teams channel",
                files_found=0,
                files_processed=0,
                failed=[]
            )
        
        processed = 0
        failed_files = []
        
        # 2. Process each file
        for file_info in cv_files:
            try:
                file_name = file_info["name"]
                content_url = file_info["content_url"]
                team_id = file_info["team_id"]
                
                # Generate deterministic ID
                candidate_id = cv_parser.generate_candidate_id(file_name)
                
                # Skip if already exists
                if await CandidateRepository.exists(db, candidate_id):
                    logger.info(f"Candidate {candidate_id} already exists, skipping")
                    continue
                
                # Download file from Teams (using Graph API for SharePoint files)
                file_bytes = await teams_service.download_file_from_teams(
                    content_url=content_url,
                    file_name=file_name,
                    team_id=team_id
                )
                
                # Parse CV
                candidate_data = cv_parser.process(
                    file_bytes=file_bytes,
                    file_name=file_name,
                    file_url=content_url,
                    source="Teams"
                )
                
                if not candidate_data:
                    logger.warning(f"Failed to parse {file_name}")
                    failed_files.append(file_name)
                    continue
                
                # Extract raw_text
                raw_text = candidate_data.__dict__.get("raw_text", "")
                
                # Save to database
                candidate = await CandidateRepository.create(
                    db=db,
                    candidate_data=candidate_data,
                    candidate_id=candidate_id,
                    raw_text=raw_text
                )
                
                # Index in Azure AI Search (OPTIONAL)
                if search_service and settings.azure_search_endpoint:
                    try:
                        index_success = search_service.upsert_candidate(candidate)
                        status = "yes" if index_success else "failed"
                        await CandidateRepository.update_indexed_status(db, candidate_id, status)
                    except Exception as e:
                        logger.warning(f"Indexing skipped for {file_name}: {e}")
                        await CandidateRepository.update_indexed_status(db, candidate_id, "skipped")
                else:
                    await CandidateRepository.update_indexed_status(db, candidate_id, "not_required")
                
                # Upload to central SharePoint archive folder (organized by source)
                if settings.sharepoint_client_id and settings.sharepoint_client_secret:
                    try:
                        sharepoint_service = SharePointService()
                        await sharepoint_service.upload_file_to_archive(
                            file_bytes=file_bytes,
                            file_name=file_name,
                            source="Teams"
                        )
                    except Exception as e:
                        logger.warning(f"Failed to upload {file_name} to SharePoint archive: {e}")
                
                processed += 1
                logger.info(f"Processed {file_name} from Teams")
                
            except Exception as e:
                logger.error(f"Error processing {file_info.get('name', 'unknown')}: {e}")
                failed_files.append(file_info.get('name', 'unknown'))
        
        return IngestResponse(
            message=f"Teams ingestion complete. Processed {processed}/{len(cv_files)} files.",
            files_found=len(cv_files),
            files_processed=processed,
            failed=failed_files
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Teams ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=f"Teams ingestion failed: {str(e)}")


@router.post("/ims", response_model=IngestResponse)
async def ingest_from_ims(db: AsyncSession = Depends(get_db)):
    """
    Fetch candidates from IMS (Interview Management System), download resumes,
    parse them, store in SQLite, and optionally index in Azure AI Search.
    """
    logger.info("Starting IMS ingestion...")
    
    if not settings.ims_api_base_url or not settings.ims_bearer_token:
        raise HTTPException(
            status_code=400,
            detail="IMS API credentials not configured. Please set IMS_API_BASE_URL and IMS_BEARER_TOKEN in .env"
        )
    
    ims_service = IMSService()
    cv_parser = CVParserService()
    search_service = AzureSearchService() if settings.azure_search_endpoint else None
    
    try:
        # 1. Fetch resumes from IMS (page=1, per_page=10)
        resumes = await ims_service.get_resumes(page=1, per_page=10)
        logger.info(f"Fetched {len(resumes)} resumes from IMS")
        
        if not resumes:
            return IngestResponse(
                message="No resumes found in IMS",
                files_found=0,
                files_processed=0,
                failed=[]
            )
        
        processed = 0
        failed_files = []
        
        # 2. Process each resume
        for resume_info in resumes:
            try:
                file_name = resume_info["filename"]
                file_bytes = resume_info["content"]
                
                logger.info(f"Processing IMS resume: {file_name}")
                
                # Upload to SharePoint archive first
                sharepoint_url = None
                if settings.sharepoint_client_id and settings.sharepoint_client_secret:
                    try:
                        sharepoint_service = SharePointService()
                        sharepoint_url = await sharepoint_service.upload_file_to_archive(
                            file_bytes=file_bytes,
                            file_name=file_name,
                            source="IMS"
                        )
                        logger.info(f"Uploaded {file_name} to SharePoint: {sharepoint_url}")
                    except Exception as e:
                        logger.warning(f"Failed to upload {file_name} to SharePoint: {e}")
                
                # Parse the CV
                candidate_data = cv_parser.process(
                    file_bytes=file_bytes,
                    file_name=file_name,
                    file_url=sharepoint_url or "IMS",
                    source="IMS"
                )
                
                if not candidate_data:
                    logger.warning(f"Failed to parse {file_name}")
                    failed_files.append(file_name)
                    continue
                
                # Extract raw_text from candidate_data
                raw_text = candidate_data.__dict__.get("raw_text", "")
                
                # Check if candidate already exists
                candidate_id = cv_parser.generate_candidate_id(file_name)
                existing = await CandidateRepository.get_by_id(db, candidate_id)
                
                if existing:
                    logger.info(f"Candidate {candidate_id} already exists, skipping...")
                    continue
                
                # Create candidate in database
                candidate = await CandidateRepository.create(
                    db=db,
                    candidate_data=candidate_data,
                    candidate_id=candidate_id,
                    raw_text=raw_text
                )
                logger.info(f"Created candidate: {candidate.full_name} (ID: {candidate.id})")
                
                # Index in Azure AI Search if available
                if search_service and settings.azure_search_endpoint:
                    try:
                        index_success = search_service.upsert_candidate(candidate)
                        status = "yes" if index_success else "failed"
                        await CandidateRepository.update_indexed_status(db, candidate.id, status)
                    except Exception as e:
                        logger.warning(f"Indexing skipped for {file_name}: {e}")
                        await CandidateRepository.update_indexed_status(db, candidate.id, "skipped")
                else:
                    await CandidateRepository.update_indexed_status(db, candidate.id, "not_required")
                
                processed += 1
                logger.info(f"Processed {file_name} from IMS")
                
            except Exception as e:
                logger.error(f"Error processing {resume_info.get('filename', 'unknown')}: {e}")
                failed_files.append(resume_info.get('filename', 'unknown'))
        
        return IngestResponse(
            message=f"IMS ingestion complete. Processed {processed}/{len(resumes)} resumes.",
            files_found=len(resumes),
            files_processed=processed,
            failed=failed_files
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"IMS ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=f"IMS ingestion failed: {str(e)}")
    

@router.post("/local", response_model=IngestResponse)
async def ingest_from_local_folder(db: AsyncSession = Depends(get_db)):
    """
    Ingest CVs from local folder (configured in .env as LOCAL_CV_FOLDER).
    Useful for testing without SharePoint.
    """
    logger.info("Starting local folder ingestion...")
    
    cv_parser = CVParserService()
    search_service = AzureSearchService() if settings.azure_search_endpoint else None
    
    try:
        local_folder = Path(settings.local_cv_folder)
        
        if not local_folder.exists():
            raise HTTPException(
                status_code=404,
                detail=f"Local CV folder not found: {local_folder}. Create it and add CV files."
            )
        
        # Find all PDF and DOCX files
        cv_files = list(local_folder.glob("*.pdf")) + list(local_folder.glob("*.docx")) + list(local_folder.glob("*.doc"))
        
        logger.info(f"Found {len(cv_files)} CV files in {local_folder}")
        
        if not cv_files:
            return IngestResponse(
                message=f"No CV files found in {local_folder}",
                files_found=0,
                files_processed=0,
                failed=[]
            )
        
        processed = 0
        failed_files = []
        
        for file_path in cv_files:
            try:
                file_name = file_path.name
                
                # Generate deterministic ID
                candidate_id = cv_parser.generate_candidate_id(file_name)
                
                # Skip if already exists
                if await CandidateRepository.exists(db, candidate_id):
                    logger.info(f"Candidate {candidate_id} already exists, skipping")
                    continue
                
                # Read file
                file_bytes = file_path.read_bytes()
                
                # Parse CV
                candidate_data = cv_parser.process(
                    file_bytes=file_bytes,
                    file_name=file_name,
                    file_url=str(file_path),
                    source="LocalFolder"
                )
                
                if not candidate_data:
                    logger.warning(f"Failed to parse {file_name}")
                    failed_files.append(file_name)
                    continue
                
                # Extract raw_text
                raw_text = candidate_data.__dict__.get("raw_text", "")
                
                # Save to database
                candidate = await CandidateRepository.create(
                    db=db,
                    candidate_data=candidate_data,
                    candidate_id=candidate_id,
                    raw_text=raw_text
                )
                
                # Index in Azure AI Search (OPTIONAL)
                if search_service and settings.azure_search_endpoint:
                    try:
                        index_success = search_service.upsert_candidate(candidate)
                        status = "yes" if index_success else "failed"
                        await CandidateRepository.update_indexed_status(db, candidate_id, status)
                    except Exception as e:
                        logger.warning(f"Indexing skipped for {file_name}: {e}")
                        await CandidateRepository.update_indexed_status(db, candidate_id, "skipped")
                else:
                    await CandidateRepository.update_indexed_status(db, candidate_id, "not_required")
                
                # Upload to central SharePoint archive folder (organized by source)
                if settings.sharepoint_client_id and settings.sharepoint_client_secret:
                    try:
                        sharepoint_service = SharePointService()
                        await sharepoint_service.upload_file_to_archive(
                            file_bytes=file_bytes,
                            file_name=file_name,
                            source="LocalFolder"
                        )
                    except Exception as e:
                        logger.warning(f"Failed to upload {file_name} to SharePoint archive: {e}")
                
                processed += 1
                logger.info(f"Processed {file_name}")
                
            except Exception as e:
                logger.error(f"Error processing {file_path.name}: {e}")
                failed_files.append(file_path.name)
        
        return IngestResponse(
            message=f"Local ingestion complete. Processed {processed}/{len(cv_files)} files.",
            files_found=len(cv_files),
            files_processed=processed,
            failed=failed_files
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Local ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=f"Local ingestion failed: {str(e)}")


@router.post("/upload", response_model=CandidateOut)
async def upload_single_cv(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    """
    Upload a single CV file for processing.
    Supports PDF and DOCX files.
    """
    logger.info(f"Uploading single CV: {file.filename}")
    
    # Validate file type
    if not file.filename.lower().endswith(('.pdf', '.docx', '.doc')):
        raise HTTPException(
            status_code=400,
            detail="Only PDF and DOCX files are supported"
        )
    
    cv_parser = CVParserService()
    search_service = AzureSearchService() if settings.azure_search_endpoint else None
    
    try:
        # Read file bytes
        file_bytes = await file.read()
        
        # Generate deterministic ID
        candidate_id = cv_parser.generate_candidate_id(file.filename)
        
        # Check if already exists
        existing = await CandidateRepository.get_by_id(db, candidate_id)
        if existing:
            logger.info(f"Candidate {candidate_id} already exists, returning existing")
            await db.refresh(existing)  # Ensure all attributes are loaded
            return existing
        
        # Upload to SharePoint archive first to get the URL
        sharepoint_url = None
        if settings.sharepoint_client_id and settings.sharepoint_client_secret:
            try:
                sharepoint_service_upload = SharePointService()
                sharepoint_url = await sharepoint_service_upload.upload_file_to_archive(
                    file_bytes=file_bytes,
                    file_name=file.filename,
                    source="Upload"
                )
                if not sharepoint_url:
                    logger.warning(f"Failed to upload {file.filename} to SharePoint archive")
            except Exception as e:
                logger.warning(f"Failed to upload {file.filename} to SharePoint archive: {e}")
        
        # Parse CV with proper SharePoint URL
        candidate_data = cv_parser.process(
            file_bytes=file_bytes,
            file_name=file.filename,
            file_url=sharepoint_url or "uploaded",  # Use SharePoint URL if available
            source="Upload"
        )
        
        if not candidate_data:
            raise HTTPException(
                status_code=422,
                detail=f"Failed to parse CV: {file.filename}"
            )
        
        # Extract raw_text
        raw_text = candidate_data.__dict__.get("raw_text", "")
        
        # Save to database
        candidate = await CandidateRepository.create(
            db=db,
            candidate_data=candidate_data,
            candidate_id=candidate_id,
            raw_text=raw_text
        )
        
        # Index in Azure AI Search (OPTIONAL)
        if search_service and settings.azure_search_endpoint:
            try:
                index_success = search_service.upsert_candidate(candidate)
                status = "yes" if index_success else "failed"
                await CandidateRepository.update_indexed_status(db, candidate_id, status)
            except Exception as e:
                logger.warning(f"Indexing skipped: {e}")
                await CandidateRepository.update_indexed_status(db, candidate_id, "skipped")
        else:
            await CandidateRepository.update_indexed_status(db, candidate_id, "not_required")
        
        # Refresh to load all attributes before returning
        await db.refresh(candidate)
        
        logger.info(f"Successfully uploaded and processed {file.filename}")
        return candidate
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

