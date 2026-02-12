"""Validador usando a API pública do Mercado Livre (sem autenticação).

Consulta:
  - GET https://api.mercadolibre.com/items/{ITEM_ID} → dados do produto
  - GET https://api.mercadolibre.com/items/{ITEM_ID}/descriptions → descrição
  - Páginas públicas de cupons do ML para verificar existência
"""

from __future__ import annotations

import logging
import re

import httpx

from ..models import CouponInfo, ProductInfo

logger = logging.getLogger(__name__)

ML_API_BASE = "https://api.mercadolibre.com"
ML_SITE_BASE = "https://www.mercadolivre.com.br"


async def fetch_product_info(item_id: str, timeout: float = 10.0) -> ProductInfo | None:
    """Busca informações do produto via API pública do ML.

    Args:
        item_id: ID do item (ex: MLB1234567).
        timeout: Timeout em segundos.

    Returns:
        ProductInfo ou None se não encontrado.
    """
    url = f"{ML_API_BASE}/items/{item_id}"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout)) as client:
            resp = await client.get(url)
            if resp.status_code == 404:
                logger.warning("Produto %s não encontrado na API", item_id)
                return None
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        logger.error("Erro ao buscar produto %s: %s", item_id, exc)
        return None

    price = data.get("price", 0)
    original_price = data.get("original_price")
    base_price = data.get("base_price")

    has_promotion = original_price is not None and original_price > price
    promo_pct = None
    if has_promotion and original_price:
        promo_pct = round((1 - price / original_price) * 100, 1)

    return ProductInfo(
        item_id=item_id,
        title=data.get("title", ""),
        current_price=price,
        original_price=original_price,
        base_price=base_price,
        currency=data.get("currency_id", "BRL"),
        available_quantity=data.get("available_quantity", 0),
        status=data.get("status", "unknown"),
        seller_id=data.get("seller_id"),
        permalink=data.get("permalink"),
        has_promotion=has_promotion,
        promotion_discount_percent=promo_pct,
    )


async def check_coupon_on_public_pages(
    coupon_code: str, timeout: float = 15.0
) -> CouponInfo:
    """Tenta encontrar informações sobre o cupom em páginas públicas do ML.

    Verifica:
    1. Página de cupons do dia (/cupons)
    2. Páginas de ofertas e campanhas
    3. Busca por texto do cupom no site

    Args:
        coupon_code: Código do cupom (ex: OFERTADEHOJE).
        timeout: Timeout em segundos.

    Returns:
        CouponInfo com o que foi encontrado.
    """
    info = CouponInfo(code=coupon_code)

    # Páginas conhecidas de cupons do ML
    coupon_pages = [
        f"{ML_SITE_BASE}/cupons",
        f"{ML_SITE_BASE}/l/cupons-todos-os-dias",
        f"{ML_SITE_BASE}/ofertas/cupons",
    ]

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 13) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Mobile Safari/537.36"
        ),
        "Accept-Language": "pt-BR,pt;q=0.9",
    }

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(timeout),
        follow_redirects=True,
        headers=headers,
    ) as client:
        for page_url in coupon_pages:
            try:
                resp = await client.get(page_url)
                if resp.status_code != 200:
                    continue
                text = resp.text

                # Busca o código do cupom no conteúdo da página
                if re.search(re.escape(coupon_code), text, re.IGNORECASE):
                    info.found_on_page = True
                    info.page_url = page_url

                    # Tenta extrair detalhes (valor mínimo, desconto máximo, etc)
                    _extract_coupon_details(text, coupon_code, info)
                    break

            except httpx.HTTPError as exc:
                logger.debug("Erro ao acessar %s: %s", page_url, exc)
                continue

    return info


def _extract_coupon_details(html: str, coupon_code: str, info: CouponInfo) -> None:
    """Extrai detalhes do cupom do HTML da página."""
    # Busca blocos de texto ao redor do código do cupom
    pattern = re.compile(
        rf"(.{{0,500}}{re.escape(coupon_code)}.{{0,500}})",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(html)
    if not match:
        return

    context = match.group(1)

    # Tenta achar valor mínimo de compra
    min_match = re.search(
        r"(?:m[ií]nimo|compras?\s+acima|a\s+partir)\s+(?:de\s+)?R\$\s*([\d.,]+)",
        context,
        re.IGNORECASE,
    )
    if min_match:
        from ..parser import _parse_brl
        info.min_purchase = _parse_brl(min_match.group(1))

    # Tenta achar desconto máximo
    max_match = re.search(
        r"(?:m[aá]ximo|at[eé]|desconto\s+de)\s+R\$\s*([\d.,]+)",
        context,
        re.IGNORECASE,
    )
    if max_match:
        from ..parser import _parse_brl
        info.max_discount = _parse_brl(max_match.group(1))

    # Tenta achar validade
    date_match = re.search(
        r"(?:v[aá]lido|at[eé]|expira)\s+(?:at[eé]\s+)?(\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?)",
        context,
        re.IGNORECASE,
    )
    if date_match:
        info.valid_until = date_match.group(1)
