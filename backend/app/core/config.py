from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[2] / ".env", extra="ignore")

    database_url: str = "sqlite:///./twiggy.db"
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    dataset_dir: str = str((Path(__file__).resolve().parents[3] / "dataset").resolve())
    delivery_speed_kmh: float = 30.0
    order_transition_seconds: int = 60
    llm_provider: str = "openai-compatible"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    mcp_url: str = "http://127.0.0.1:8000/mcp/"
    cors_origins: str = (
        "http://localhost:5173,"
        "http://127.0.0.1:5173,"
        "http://localhost:5174,"
        "http://127.0.0.1:5174,"
        "https://twiggy-genie-lovat-two.vercel.app"
    )

    @property
    def allowed_cors_origins(self) -> list[str]:
        required_production_origin = "https://twiggy-genie-lovat-two.vercel.app"
        origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        if required_production_origin not in origins:
            origins.append(required_production_origin)
        return origins

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        if value in ("", "replace-with-a-long-random-secret") or len(value) < 32:
            raise ValueError("JWT_SECRET must be set and contain at least 32 characters")
        return value

    @field_validator("delivery_speed_kmh")
    @classmethod
    def validate_delivery_speed(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("DELIVERY_SPEED_KMH must be greater than zero")
        return value

    @field_validator("order_transition_seconds")
    @classmethod
    def validate_transition_seconds(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("ORDER_TRANSITION_SECONDS must be greater than zero")
        return value


settings = Settings()
