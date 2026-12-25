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

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        if value in ("", "replace-with-a-long-random-secret") or len(value) < 32:
            raise ValueError("JWT_SECRET must be set and contain at least 32 characters")
        return value


settings = Settings()
