"""Resolução de URLs curtas/afiliados do Mercado Livre e extração de item IDs."""

from __future__ import annotations

import logging
import re

import httpx

from .models import ResolvedURL

logger = logging.getLogger(__name__)

# Padrões para extrair o ID do item MLB das URLs do ML
_ITEM_ID_PATTERNS = [
    # produto.mercadolivre.com.br/MLB-1234567-titulo_JM
    re.compile(r"(MLB)-?(\d+)", re.IGNORECASE),
    # /p/MLB12345678
    re.compile(r"/p/(MLB\d+)", re.IGNORECASE),
]


def extract_item_id(url: str) -> str | None:
    """Extrai o item ID (ex: MLB1234567) de uma URL do Mercado Livre."""
    for pattern in _ITEM_ID_PATTERNS:
        match = pattern.search(url)
        if match:
            groups = match.groups()
            if len(groups) == 2:
                # Padrão MLB-1234567: juntar prefixo + número
                return f"{groups[0].upper()}{groups[1]}"
            else:
                # Padrão /p/MLB12345678
                return groups[0].upper()
    return None


async def resolve_url(url: str, timeout: float = 15.0) -> ResolvedURL:
    """Segue redirects de URLs curtas/afiliados até a URL final do produto.

    Args:
        url: URL curta ou de afiliado (ex: https://mercadolivre.com/sec/2mVwuPZ)
        timeout: Timeout em segundos para a resolução.

    Returns:
        ResolvedURL com a URL original, URL final e item ID extraído.
    """
    final_url = url
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=httpx.Timeout(timeout),
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Linux; Android 13) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Mobile Safari/537.36"
                ),
            },
        ) as client:
            response = await client.head(url)
            final_url = str(response.url)
    except httpx.HTTPError as exc:
        logger.warning("Erro ao resolver URL %s: %s", url, exc)
        # Tenta GET como fallback (alguns servers não suportam HEAD)
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=httpx.Timeout(timeout),
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Linux; Android 13) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Mobile Safari/537.36"
                    ),
                },
            ) as client:
                response = await client.get(url)
                final_url = str(response.url)
        except httpx.HTTPError as exc2:
            logger.error("Falha ao resolver URL %s: %s", url, exc2)

    item_id = extract_item_id(final_url)
    # Se não encontrou na URL final, tenta na original
    if not item_id:
        item_id = extract_item_id(url)

    return ResolvedURL(
        original_url=url,
        final_url=final_url,
        item_id=item_id,
    )
