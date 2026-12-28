import os
from typing import List
from pydantic import BaseModel

# Attempt to load dotenv if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
    class _ConfigBase(BaseSettings):
        model_config = SettingsConfigDict(
            env_file=".env",
            env_file_encoding="utf-8",
            extra="ignore"
        )
except ImportError:
    class _ConfigBase(BaseModel):
        pass

class Settings(_ConfigBase):
    PROJECT_NAME: str = os.getenv("PROJECT_NAME", "nexus")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    TESTING: bool = os.getenv("TESTING", "False").lower() in ("true", "1", "yes")
    DEBUG: bool = os.getenv("DEBUG", "True").lower() in ("true", "1", "yes")
    API_V1_PREFIX: str = os.getenv("API_V1_PREFIX", "/api/v1")
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))

    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production-1234567890")
    ALLOWED_HOSTS: List[str] = ["*"]

    # Database
    DATABASE_PATH: str = os.getenv("DATABASE_PATH", "nexus.db")

    # Redis Cache & Message Broker
    REDIS_HOST: str = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT: int = int(os.getenv("REDIS_PORT", "6379"))
    REDIS_DB: int = int(os.getenv("REDIS_DB", "0"))
    REDIS_CACHE_TTL: int = int(os.getenv("REDIS_CACHE_TTL", "86400"))
    REDIS_ENABLED: bool = os.getenv("REDIS_ENABLED", "1").lower() not in ("0", "false", "no")
    REDIS_RETRY_SECONDS: float = float(os.getenv("REDIS_RETRY_SECONDS", "30"))
    # Response cache TTL (LRU and Redis); defaults to REDIS_CACHE_TTL.
    CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", os.getenv("REDIS_CACHE_TTL", "86400")))
    # In-process LRU memory budget (a cached response is ~20-35 KB; 64 MB ~ 2-3k entries).
    CACHE_MAX_MB: float = float(os.getenv("NEXUS_CACHE_MAX_MB", "64"))

    # Request limits and controlled concurrency (production readiness v1.0)
    MAX_INPUT_CHARS: int = int(os.getenv("NEXUS_MAX_INPUT_CHARS", "5000"))
    MAX_BATCH_ITEMS: int = int(os.getenv("NEXUS_MAX_BATCH_ITEMS", "100"))
    MAX_WS_MESSAGE_BYTES: int = int(os.getenv("NEXUS_MAX_WS_MESSAGE_BYTES", "65536"))
    # Pipeline computations running at once (PRISM inference itself is serialized
    # by the adapter lock; extra slots let phonetic/STAIR work and cache misses for
    # Kannada-only input proceed). Requests beyond MAX_CONCURRENCY + MAX_QUEUE are
    # rejected with 503 instead of queueing without bound.
    PIPELINE_MAX_CONCURRENCY: int = int(os.getenv("NEXUS_MAX_CONCURRENCY", "4"))
    PIPELINE_MAX_QUEUE: int = int(os.getenv("NEXUS_MAX_QUEUE", "32"))
    PIPELINE_QUEUE_TIMEOUT_S: float = float(os.getenv("NEXUS_QUEUE_TIMEOUT_S", "10"))
    PIPELINE_REQUEST_TIMEOUT_S: float = float(os.getenv("NEXUS_REQUEST_TIMEOUT_S", "30"))

    # Observability: metrics endpoint on by default; user text is never logged
    # unless explicitly enabled for debugging.
    METRICS_ENABLED: bool = os.getenv("NEXUS_METRICS_ENABLED", "1").lower() not in ("0", "false", "no")
    LOG_INPUT_TEXT: bool = os.getenv("NEXUS_LOG_INPUT_TEXT", "0").lower() in ("1", "true", "yes")

    @property
    def REDIS_URL(self) -> str:
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    # PostgreSQL Database
    POSTGRES_SERVER: str = os.getenv("POSTGRES_SERVER", "localhost")
    POSTGRES_PORT: int = int(os.getenv("POSTGRES_PORT", "5432"))
    POSTGRES_USER: str = os.getenv("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "postgres")
    POSTGRES_DB: str = os.getenv("POSTGRES_DB", "nexus_db")

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # Kafka / Redpanda Streaming
    KAFKA_BOOTSTRAP_SERVERS: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    KAFKA_TOPIC_TELEMETRY: str = os.getenv("KAFKA_TOPIC_TELEMETRY", "transliteration-telemetry")
    KAFKA_TOPIC_QUARANTINE: str = os.getenv("KAFKA_TOPIC_QUARANTINE", "raw-corrections-quarantine")
    KAFKA_TOPIC_TOC_SYNC: str = os.getenv("KAFKA_TOPIC_TOC_SYNC", "stair-toc-sync")

settings = Settings()
