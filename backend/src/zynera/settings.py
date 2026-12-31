from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/src/zynera/settings.py -> parents[3] is the repository root
_REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Process-level settings. Override any field with a ZYNERA_* env var or a .env file."""

    model_config = SettingsConfigDict(env_prefix="ZYNERA_", env_file=".env", extra="ignore")

    config_dir: Path = _REPO_ROOT / "configs"


@lru_cache
def get_settings() -> Settings:
    return Settings()