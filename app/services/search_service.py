import logging
from typing import List, Optional

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchIndex,
    SearchField,
    SearchFieldDataType,
    SimpleField,
    SearchableField,
    VectorSearch,
    HnswAlgorithmConfiguration,
    VectorSearchProfile,
    SemanticConfiguration,
    SemanticSearch,
    SemanticPrioritizedFields,
    SemanticField,
)
from openai import AzureOpenAI

from app.core.config import get_settings
from app.models.candidate import Candidate

logger = logging.getLogger(__name__)
settings = get_settings()

_openai_client = AzureOpenAI(
    azure_endpoint=settings.azure_openai_endpoint,
    api_key=settings.azure_openai_api_key,
    api_version=settings.azure_openai_api_version,
)

EMBEDDING_DIMENSIONS = 1536  # text-embedding-3-small


class AzureSearchService:

    def __init__(self):
        credential = AzureKeyCredential(settings.azure_search_api_key)
        self.index_client = SearchIndexClient(
            endpoint=settings.azure_search_endpoint,
            credential=credential,
        )
        self.search_client = SearchClient(
            endpoint=settings.azure_search_endpoint,
            index_name=settings.azure_search_index_name,
            credential=credential,
        )

    # ── Index creation ───────────────────────────────────────────────────────

    def create_index_if_not_exists(self):
        """Create the Azure AI Search index with vector + keyword fields."""
        existing = [i.name for i in self.index_client.list_indexes()]
        if settings.azure_search_index_name in existing:
            logger.info(f"Index '{settings.azure_search_index_name}' already exists.")
            return

        fields = [
            SimpleField(name="id", type=SearchFieldDataType.String, key=True, filterable=True),
            SearchableField(name="full_name", type=SearchFieldDataType.String),
            SimpleField(name="email", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="skills_text", type=SearchFieldDataType.String),   # joined skill string
            SimpleField(name="seniority", type=SearchFieldDataType.String, filterable=True, facetable=True),
            SimpleField(name="location", type=SearchFieldDataType.String, filterable=True, facetable=True),
            SimpleField(name="availability", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="availability_days", type=SearchFieldDataType.Double, filterable=True, sortable=True),
            SimpleField(name="total_experience_years", type=SearchFieldDataType.Double, filterable=True, sortable=True),
            SearchableField(name="current_role", type=SearchFieldDataType.String),
            SearchableField(name="domains_text", type=SearchFieldDataType.String),
            SearchableField(name="raw_text", type=SearchFieldDataType.String),
            SimpleField(name="source", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="source_file_url", type=SearchFieldDataType.String),
            # Vector field for semantic/embedding search
            SearchField(
                name="embedding",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=EMBEDDING_DIMENSIONS,
                vector_search_profile_name="candidate-profile",
            ),
        ]

        vector_search = VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
            profiles=[VectorSearchProfile(name="candidate-profile", algorithm_configuration_name="hnsw")],
        )

        semantic_config = SemanticConfiguration(
            name="candidate-semantic",
            prioritized_fields=SemanticPrioritizedFields(
                content_fields=[SemanticField(field_name="raw_text")],
                keywords_fields=[SemanticField(field_name="skills_text")],
            ),
        )

        index = SearchIndex(
            name=settings.azure_search_index_name,
            fields=fields,
            vector_search=vector_search,
            semantic_search=SemanticSearch(configurations=[semantic_config]),
        )

        self.index_client.create_index(index)
        logger.info(f"Created Azure AI Search index: {settings.azure_search_index_name}")

    # ── Embeddings ───────────────────────────────────────────────────────────

    def get_embedding(self, text: str) -> List[float]:
        text = text[:8000]  # token safety
        response = _openai_client.embeddings.create(
            model=settings.azure_openai_embedding_deployment,
            input=text,
        )
        return response.data[0].embedding

    # ── Upsert ───────────────────────────────────────────────────────────────

    def upsert_candidate(self, candidate: Candidate) -> bool:
        """Index a single candidate into Azure AI Search."""
        try:
            skills_text = ", ".join(candidate.skills or [])
            domains_text = ", ".join(candidate.domains or [])
            embed_text = f"{candidate.full_name or ''} {skills_text} {candidate.current_role or ''} {candidate.raw_text or ''}"

            doc = {
                "id": candidate.id,
                "full_name": candidate.full_name,
                "email": candidate.email,
                "skills_text": skills_text,
                "seniority": candidate.seniority,
                "location": candidate.location,
                "availability": candidate.availability,
                "availability_days": candidate.availability_days,
                "total_experience_years": candidate.total_experience_years,
                "current_role": candidate.current_role,
                "domains_text": domains_text,
                "raw_text": (candidate.raw_text or "")[:5000],
                "source": candidate.source,
                "source_file_url": candidate.source_file_url,
                "embedding": self.get_embedding(embed_text),
            }

            self.search_client.upload_documents(documents=[doc])
            return True

        except Exception as e:
            logger.error(f"Failed to index candidate {candidate.id}: {e}")
            return False

    # ── Search ───────────────────────────────────────────────────────────────

    def hybrid_search(self, query: str, top: int = 10, filters: Optional[dict] = None) -> List[dict]:
        """
        Hybrid search: keyword + vector search combined.
        Returns raw result dicts from Azure AI Search.
        """
        query_embedding = self.get_embedding(query)

        # Build OData filter string
        filter_str = None
        if filters:
            parts = []
            if filters.get("location"):
                parts.append(f"location eq '{filters['location']}'")
            if filters.get("seniority"):
                parts.append(f"seniority eq '{filters['seniority']}'")
            if filters.get("availability_days") is not None:
                parts.append(f"availability_days le {filters['availability_days']}")
            if parts:
                filter_str = " and ".join(parts)

        from azure.search.documents.models import VectorizedQuery
        vector_query = VectorizedQuery(
            vector=query_embedding,
            k_nearest_neighbors=top,
            fields="embedding",
        )

        results = self.search_client.search(
            search_text=query,
            vector_queries=[vector_query],
            filter=filter_str,
            top=top,
            select=[
                "id", "full_name", "email", "skills_text", "seniority",
                "location", "availability", "availability_days",
                "total_experience_years", "current_role", "domains_text",
                "source", "source_file_url",
            ],
        )

        return [dict(r) for r in results]