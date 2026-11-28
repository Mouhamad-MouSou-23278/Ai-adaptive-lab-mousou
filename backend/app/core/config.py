from typing import List, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Platform Metadata Database
    DATABASE_URL: str = "postgresql+asyncpg://labuser:labpassword@localhost:5433/labdb"

    # Dedicated Isolated Sandbox PostgreSQL Server (separate from platform DB)
    SANDBOX_DB_ADMIN_DSN: str = (
        "postgresql://sandbox_admin:sandbox_admin_secret_change_me@127.0.0.1:5434/postgres"
    )
    SANDBOX_DB_CONTAINER_HOST: str = "labsandboxdb"
    SANDBOX_DB_CONTAINER_PORT: int = 5432
    SANDBOX_DB_NETWORK: str = "lab_sandbox_internal"
    SQL_MAX_ROWS: int = 200
    SQL_STATEMENT_TIMEOUT_MS: int = 10000

    # JWT
    SECRET_KEY: str = "change-me-to-a-long-random-string-at-least-32-chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    # Docker execution limits
    DOCKER_SOCKET: str = "unix:///var/run/docker.sock"
    EXECUTION_NETWORK: str = "none"
    MAX_EXECUTION_TIME_SECONDS: int = 30
    MAX_OUTPUT_BYTES: int = 1048576  # 1MB
    MAX_MEMORY_MB: int = 256
    MAX_PIDS: int = 50

    # Multi-Provider LLM Chain & Auto-Cycling Circuit Breaker Settings
    LLM_PROVIDER: str = "gemini"
    LLM_FALLBACK_ORDER: str = "gemini,groq,openai,ollama"
    LLM_CYCLE_ROTATION: bool = True
    LLM_COOLDOWN_SECONDS: int = 30
    LLM_FAILURE_THRESHOLD: int = 2
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash"
    GEMINI_FALLBACK_MODELS: str = (
        "gemini-3.5-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite,"
        "gemini-3-flash-preview,gemini-flash-latest,gemini-2.5-flash"
    )
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    OLLAMA_ENABLED: bool = False
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    LLM_MAX_REQUESTS_PER_MINUTE: int = 40
    LLM_REQUEST_TIMEOUT_SECONDS: int = 35

    # Feature Flags & ML Pipeline Artifact
    ENABLE_ML_RECOMMENDATIONS: bool = True
    ML_MODEL_PATH: str = "./ml/artifacts/adaptive_model.joblib"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # CORS
    ALLOWED_ORIGINS: Union[List[str], str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def parse_allowed_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    # App
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
