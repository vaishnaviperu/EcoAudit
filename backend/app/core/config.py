from functools import lru_cache
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")
    app_name: str = "EcoAudit AI"
    app_version: str = "0.1.0"
    environment: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://ecoaudit:ecoaudit@localhost:5432/ecoaudit"
    qdrant_url: str = "http://localhost:6333"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.8-flash"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768
    embedding_batch: int = 5
    collection: str = "ecoaudit_chunks"
    upload_dir: str = "data/uploads"
    max_upload_mb: int = 20
    chunk_size: int = 1500
    chunk_overlap: int = 200
    chunk_strategy: str = "structure"
    semantic_threshold: float = 0.6
    query_rewrite: bool = True
    rerank_enabled: bool = True
    reranker_model: str = "BAAI/bge-reranker-base"
    allow_registration: bool = True
    cors_origins: str = "http://localhost:5173"
    timeout_seconds: int = 15

@lru_cache
def get_settings() -> Settings:
    return Settings()
