"""FastAPI server — endpoint principal para validação de cupons do ML."""

from __future__ import annotations

import logging
import sys
import time
from collections import OrderedDict
from datetime import datetime

import uvicorn
from fastapi import FastAPI

from .config import settings
from .models import (
    CouponStatus,
    HealthResponse,
    ValidationRequest,
    ValidationResponse,
)
from .parser import parse_message
from .validators.orchestrator import validate

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="ML Coupon Validator",
    description="Validador de cupons do Mercado Livre via API pública + browser",
    version="2.0.0",
)


@app.on_event("startup")
async def startup_event() -> None:
    """Inicializa o browser se habilitado."""
    if settings.browser_enabled:
        try:
            from .validators.browser import get_browser_validator
            await get_browser_validator()
            logger.info("Browser validator inicializado no startup")
        except ImportError:
            logger.warning("ML_BROWSER_ENABLED=true mas playwright não está instalado")
        except Exception as exc:
            logger.error("Falha ao inicializar browser validator: %s", exc)


@app.on_event("shutdown")
async def shutdown_event() -> None:
    """Encerra o browser."""
    try:
        from .validators.browser import shutdown_browser_validator
        await shutdown_browser_validator()
    except ImportError:
        pass

# Cache simples em memória: chave (url+cupom) → (timestamp, response)
_cache: OrderedDict[str, tuple[float, ValidationResponse]] = OrderedDict()
MAX_CACHE_SIZE = 200


def _cache_key(url: str | None, coupon: str | None) -> str:
    return f"{(url or '').lower()}|{(coupon or '').upper()}"


def _get_cached(key: str) -> ValidationResponse | None:
    if key in _cache:
        ts, resp = _cache[key]
        if time.time() - ts < settings.cache_ttl:
            _cache.move_to_end(key)
            return resp
        del _cache[key]
    return None


def _set_cache(key: str, resp: ValidationResponse) -> None:
    _cache[key] = (time.time(), resp)
    while len(_cache) > MAX_CACHE_SIZE:
        _cache.popitem(last=False)


@app.post("/validate", response_model=ValidationResponse)
async def validate_coupon(req: ValidationRequest) -> ValidationResponse:
    """Valida um cupom do Mercado Livre.

    Aceita:
    - `message`: texto completo da mensagem promocional (o parser extrai os campos)
    - Ou campos individuais: `product_url`, `coupon_code`, `original_price`, `final_price`
    """
    # Se recebeu mensagem bruta, parsear
    if req.message:
        parsed = parse_message(req.message)
        logger.info("Mensagem parseada: cupom=%s url=%s",
                     parsed.coupon_codes, parsed.product_url)
    else:
        from .models import ParsedMessage
        parsed = ParsedMessage(
            product_url=req.product_url,
            coupon_codes=[req.coupon_code] if req.coupon_code else [],
            original_price=req.original_price,
            final_price=req.final_price,
        )

    # Verificar cache
    cache_key = _cache_key(parsed.product_url, parsed.coupon_codes[0] if parsed.coupon_codes else None)
    cached = _get_cached(cache_key)
    if cached:
        logger.info("Resultado do cache para %s", cache_key)
        return cached

    # Validar
    if not parsed.product_url:
        return ValidationResponse(
            valid=False,
            status=CouponStatus.ERROR,
            message="Nenhuma URL de produto encontrada na mensagem.",
            parsed=parsed,
        )

    if not parsed.coupon_codes:
        return ValidationResponse(
            valid=False,
            status=CouponStatus.ERROR,
            message="Nenhum código de cupom encontrado na mensagem.",
            parsed=parsed,
        )

    result = await validate(parsed)

    # Salvar no cache
    _set_cache(cache_key, result)

    return result


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Health check do serviço."""
    browser_ready = False
    if settings.browser_enabled:
        try:
            from .validators.browser import _instance
            browser_ready = _instance is not None and _instance._initialized
        except ImportError:
            pass
    return HealthResponse(
        status="ok",
        api_configured=True,
        browser_enabled=settings.browser_enabled,
        browser_ready=browser_ready,
    )


def cli() -> None:
    """Entrypoint para linha de comando (para testes rápidos)."""
    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        uvicorn.run(
            "ml_coupon_validator.main:app",
            host=settings.api_host,
            port=settings.api_port,
            reload=False,
        )
    else:
        print("Uso: ml-validator serve")
        print(f"  Inicia o servidor na porta {settings.api_port}")
        print()
        print("Ou via uvicorn:")
        print(f"  uvicorn ml_coupon_validator.main:app --host {settings.api_host} --port {settings.api_port}")


if __name__ == "__main__":
    cli()
