# Internal Staffing Assistant - POC

AI-powered candidate matching system that ingests resumes from multiple sources, processes them with GPT-4o-mini, and builds a searchable knowledge base.

## Features

- **Multi-Source Ingestion**: SharePoint, Microsoft Teams, IMS (Interview Management System), Local files
- **AI-Powered Parsing**: GPT-4o-mini extracts structured candidate data from PDFs and DOCX
- **Data Normalization**: Standardizes skills, roles, locations, and availability across all sources
- **Central Archive**: Stores all processed resumes in SharePoint organized by source
- **RESTful API**: FastAPI with async support, auto-generated docs at `/docs`
- **Matching Engine**: ML-powered candidate scoring with configurable weights
- **Hybrid Search**: Azure AI Search integration (optional, Phase 2)

## Data Sources

| Source | Status | Endpoint |
|--------|--------|----------|
| SharePoint | ✅ Active | `POST /api/ingest` |
| Microsoft Teams | ✅ Active | `POST /api/ingest/teams` |
| IMS Portal | ✅ Active | `POST /api/ingest/ims` |
| Local Folder | ✅ Active | `POST /api/ingest/local` |
| Manual Upload | ✅ Active | `POST /api/ingest/upload` |

## Quick Setup

1. **Clone and install dependencies**
```bash
git clone <repo-url>
cd Job_board_POC
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
```

2. **Configure environment**
```bash
cp .env.example .env
# Edit .env with your Azure OpenAI credentials
```

3. **Run the API**
```bash
uvicorn main:app --reload --port 8000
```

4. **Access API docs**
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## API Endpoints

### Ingestion
- `POST /api/ingest` - Ingest from SharePoint
- `POST /api/ingest/teams` - Ingest from Teams channels
- `POST /api/ingest/ims` - Ingest from IMS portal
- `POST /api/ingest/local` - Ingest from local folder
- `POST /api/ingest/upload` - Upload single file

### Candidates
- `GET /api/candidates` - List all candidates (with pagination)
- `GET /api/candidates/{id}` - Get candidate details
- `DELETE /api/candidates/{id}` - Delete candidate
- `GET /api/candidates/stats/count` - Get total count

### Search (Phase 2)
- `POST /api/search` - Hybrid search with AI matching

## Tech Stack

- **Framework**: FastAPI (Python 3.10+)
- **Database**: SQLite (async with aiosqlite)
- **AI**: Azure OpenAI (GPT-4o-mini for parsing)
- **Search**: Azure AI Search (optional)
- **Integration**: Microsoft Graph API (SharePoint, Teams)
- **Parsing**: pypdf (PDF), zipfile + XML (DOCX)

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Data Sources                            │
│  SharePoint │ Teams │ IMS Portal │ Local Files │ Upload     │
└────────────┬────────────────────────────────────────────────┘
             │
             ▼
┌─────────────────────────────────────────────────────────────┐
│                   Ingestion Layer                            │
│  • Download/Fetch resumes                                    │
│  • Upload to SharePoint archive (/All_CVs/{source}/)         │
└────────────┬────────────────────────────────────────────────┘
             │
             ▼
┌─────────────────────────────────────────────────────────────┐
│                  Processing Pipeline                         │
│  1. Text Extraction (PDF/DOCX)                               │
│  2. GPT-4o-mini Parsing (structured extraction)              │
│  3. Data Normalization (skills, roles, availability)         │
└────────────┬────────────────────────────────────────────────┘
             │
             ▼
┌─────────────────────────────────────────────────────────────┐
│                   Storage Layer                              │
│  • SQLite Database (candidate profiles)                      │
│  • SharePoint Archive (original resumes)                     │
│  • Azure AI Search (optional, Phase 2)                       │
└─────────────────────────────────────────────────────────────┘
             │
             ▼
┌─────────────────────────────────────────────────────────────┐
│                  Matching Engine                             │
│  • Query parsing (LLM-based)                                 │
│  • Hybrid search (keyword + vector)                          │
│  • Weighted scoring (skill 35%, role 20%, exp 15%...)        │
│  • Match classification (Direct/Near/Adjacent)               │
└─────────────────────────────────────────────────────────────┘
```

## Data Normalization

Automatic standardization of:
- **Skills**: ReactJS → React, NodeJS → Node.js, .net core → .NET (80+ mappings)
- **Roles**: SDET → QA Automation Engineer, Full Stack Dev → Full Stack Developer
- **Locations**: Bangalore → Bengaluru, India, NY → New York, USA
- **Availability**: Immediate → 0 days, 2 weeks → 14 days

## Configuration

Key environment variables:

| Variable | Required | Description |
|----------|----------|-------------|
| `AZURE_OPENAI_ENDPOINT` | ✅ Yes | Azure OpenAI resource endpoint |
| `AZURE_OPENAI_API_KEY` | ✅ Yes | API key for OpenAI |
| `AZURE_OPENAI_CHAT_DEPLOYMENT` | ✅ Yes | GPT-4o-mini deployment name |
| `SHAREPOINT_CLIENT_ID` | ⚠️ Optional | For SharePoint ingestion |
| `TEAMS_TEAM_ID` | ⚠️ Optional | For Teams ingestion |
| `IMS_API_BASE_URL` | ⚠️ Optional | For IMS ingestion |
| `AZURE_SEARCH_ENDPOINT` | ⚠️ Phase 2 | For hybrid search |

See `.env.example` for complete configuration.

## Phase 1 Status (Knowledge Base) ✅ 85% Complete

- ✅ Multi-source ingestion (SharePoint, Teams, IMS, Local)
- ✅ AI-powered resume parsing
- ✅ Data normalization engine
- ✅ SQLite storage with full schema
- ✅ SharePoint central archive
- ✅ RESTful API with CRUD operations
- ❌ ATS integration (pending)

## Phase 2 Status (AI Matching) ✅ 90% Complete

- ✅ Azure AI Search integration
- ✅ Hybrid search (keyword + vector)
- ✅ Matching engine with ML scoring
- ✅ Query parsing (LLM-based)
- ✅ Match classification (3 tiers)
- ❌ Azure AI Foundry Agent (pending)
- ❌ Teams Bot UI (pending)

## License

Internal use only - Programmers.IO
