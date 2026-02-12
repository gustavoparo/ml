"""Configurações do validador via variáveis de ambiente."""

from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "ML_"}

    # Servidor
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Timeouts (segundos)
    url_resolve_timeout: float = 15.0
    api_timeout: float = 10.0
    coupon_page_timeout: float = 15.0

    # Cache de validações (segundos) — evita re-validar o mesmo cupom+item
    cache_ttl: int = 300  # 5 minutos

    # Browser automation (Playwright) — desabilitado por padrão
    browser_enabled: bool = False
    browser_headless: bool = True
    browser_auth_state_path: str = "auth.json"
    browser_timeout: float = 30.0

    # Logging
    log_level: str = "INFO"


settings = Settings()
