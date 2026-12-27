from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://localhost/twiggy_genie"
    evaluation_database_url: str | None = None
    evaluation_database_name: str | None = None
    development_database_url: str | None = None
    evaluation_preflight_secret: str | None = None
    jwt_secret_key: str | None = None
    jwt_access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    order_confirmation_expire_minutes: int = Field(default=10, ge=1, le=1440)
    eta_average_speed_kmh: float = Field(default=25.0, gt=0, le=120)
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    mcp_server_url: str = "http://127.0.0.1:8000/mcp"
    conversation_recent_message_limit: int = Field(default=20, ge=1, le=200)
    conversation_summary_threshold: int = Field(default=30, ge=2, le=10000)
    cors_origins: list[str] = Field(
    default_factory=lambda: [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
