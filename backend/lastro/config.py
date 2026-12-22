from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LASTRO_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://lastro@127.0.0.1:5432/lastro"
    data_dir: Path = Path("data")
    frontend_dir: Path | None = None
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    # Só habilite atrás de HTTPS: em http://localhost o navegador descartaria o cookie.
    cookie_secure: bool = False
    session_hours: int = 72
    brapi_token: SecretStr | None = None
    # O plano gratuito permite 1.000 chamadas/mês; exceder viola os termos da brapi.
    brapi_monthly_limit: int = 950
    # robots.txt da CVM pede 10 segundos entre requisições.
    cvm_delay_seconds: float = 10.0
    first_statement_year: int = 2016
    timezone: str = "America/Sao_Paulo"
    log_level: str = "INFO"
    max_upload_mb: int = 200

    @property
    def psycopg_dsn(self) -> str:
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
