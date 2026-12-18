from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="P2S_", env_file=ROOT / ".env", extra="ignore")

    data_dir: Path = ROOT / "data"
    web_dir: Path = ROOT / "web" / "dist"
    model: str = "claude-opus-5-5"
    # one effort level for every call (low/medium/high); unset keeps each call's own level
    effort: str | None = None

    # uploads on the public demo
    uploads_enabled: bool = True
    upload_max_mb: int = 20
    upload_max_pages: int = 400
    uploads_per_ip_per_day: int = 3
    daily_budget_usd: float = 5.0

    lens_endpoint: str | None = None
    lens_api_key: str | None = None
    environment: str = "dev"

    @property
    def protocols(self) -> Path:
        return self.data_dir / "protocols"

    @property
    def extractions(self) -> Path:
        return self.data_dir / "extractions"


@lru_cache
def settings() -> Settings:
    return Settings()
