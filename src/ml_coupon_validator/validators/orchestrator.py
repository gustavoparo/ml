"""Orquestrador de validação — coordena os tiers de validação."""

from __future__ import annotations

import logging
from datetime import datetime

from ..models import (
    CouponStatus,
    ParsedMessage,
    ValidationResponse,
)
from ..pricing import verify_prices
from ..resolver import resolve_url
from .public_api import check_coupon_on_public_pages, fetch_product_info

logger = logging.getLogger(__name__)


async def validate(parsed: ParsedMessage) -> ValidationResponse:
    """Executa a validação completa de um cupom.

    Fluxo:
    1. Resolve a URL curta/afiliado para obter o item ID
    2. Busca dados do produto na API pública
    3. Verifica preços (site vs mensagem)
    4. Busca info do cupom em páginas públicas
    5. Determina status final

    Args:
        parsed: Dados extraídos da mensagem promocional.

    Returns:
        ValidationResponse com todos os resultados.
    """
    response = ValidationResponse(
        parsed=parsed,
        validated_at=datetime.utcnow(),
    )

    coupon_code = parsed.coupon_codes[0] if parsed.coupon_codes else None
    response.coupon_code = coupon_code

    # 1. Resolver URL para obter item ID
    resolved = None
    if parsed.product_url:
        resolved = await resolve_url(parsed.product_url)
        logger.info("URL resolvida: %s → %s (item: %s)",
                     resolved.original_url, resolved.final_url, resolved.item_id)

    # 2. Buscar dados do produto na API pública
    if resolved and resolved.item_id:
        product = await fetch_product_info(resolved.item_id)
        if product:
            response.product = product
            logger.info("Produto encontrado: %s — R$ %.2f (status: %s)",
                         product.title, product.current_price, product.status)
        else:
            response.status = CouponStatus.ERROR
            response.message = f"Produto {resolved.item_id} não encontrado na API do ML."
            return response
    else:
        response.status = CouponStatus.ERROR
        response.message = "Não foi possível resolver a URL ou extrair o item ID."
        return response

    # 3. Verificar preços
    product = response.product
    # O preço no site pode ser o original_price (se tem promoção) ou current_price
    site_base_price = product.original_price if product.original_price else product.current_price

    response.price_check = verify_prices(
        site_price=site_base_price,
        claimed_original=parsed.original_price,
        claimed_final=parsed.final_price,
        discount_amount=parsed.discount_amount,
    )

    # 4. Buscar info do cupom em páginas públicas
    if coupon_code:
        coupon_info = await check_coupon_on_public_pages(coupon_code)
        response.coupon_info = coupon_info

    # 5. Determinar status final
    response.valid, response.status, response.message = _determine_status(
        parsed, response
    )

    return response


def _determine_status(
    parsed: ParsedMessage,
    response: ValidationResponse,
) -> tuple[bool | None, CouponStatus, str]:
    """Determina o status final da validação baseado em todas as evidências."""
    product = response.product
    price_check = response.price_check
    coupon_info = response.coupon_info
    coupon_code = response.coupon_code

    # Produto inativo
    if product and product.status != "active":
        return False, CouponStatus.INVALID, (
            f"Produto {product.item_id} está com status '{product.status}'."
        )

    # Produto sem estoque
    if product and product.available_quantity == 0:
        return False, CouponStatus.INVALID, (
            f"Produto {product.item_id} está sem estoque."
        )

    # Preço original não bate com o site
    if price_check and not price_check.price_matches_site:
        diff = price_check.difference or 0
        return False, CouponStatus.INVALID, (
            f"Preço no site (R$ {price_check.site_price:.2f}) "
            f"difere do anunciado (R$ {price_check.claimed_original:.2f}). "
            f"Diferença: R$ {abs(diff):.2f}."
        )

    # Matemática do desconto não bate
    if price_check and not price_check.math_valid:
        return False, CouponStatus.INVALID, (
            "A matemática do desconto não confere: "
            f"R$ {parsed.original_price:.2f} - R$ {parsed.discount_amount:.2f} "
            f"≠ R$ {parsed.final_price:.2f}."
        )

    # Cupom encontrado em página pública → provavelmente válido
    if coupon_info and coupon_info.found_on_page:
        msg = f"Cupom {coupon_code} encontrado na página {coupon_info.page_url}."
        if coupon_info.min_purchase:
            msg += f" Compra mínima: R$ {coupon_info.min_purchase:.2f}."
        if coupon_info.max_discount:
            msg += f" Desconto máximo: R$ {coupon_info.max_discount:.2f}."
        if coupon_info.valid_until:
            msg += f" Válido até: {coupon_info.valid_until}."

        # Verificar se o preço original está acima do mínimo
        if coupon_info.min_purchase and parsed.original_price:
            if parsed.original_price < coupon_info.min_purchase:
                return False, CouponStatus.INVALID, (
                    f"Cupom {coupon_code} requer compra mínima de "
                    f"R$ {coupon_info.min_purchase:.2f}, mas o produto custa "
                    f"R$ {parsed.original_price:.2f}."
                )

        return True, CouponStatus.VALID, msg

    # Produto tem promoção ativa no ML (mas não necessariamente via cupom)
    if product and product.has_promotion:
        return None, CouponStatus.UNKNOWN, (
            f"Produto tem promoção ativa no ML ({product.promotion_discount_percent:.1f}% OFF). "
            f"Preço no site: R$ {product.current_price:.2f}. "
            f"Cupom {coupon_code} não foi encontrado em páginas públicas — "
            "não é possível confirmar se o cupom em si está ativo."
        )

    # Preço bate mas não conseguiu confirmar o cupom
    if price_check and price_check.price_matches_site:
        return None, CouponStatus.UNKNOWN, (
            f"Preço do produto confere (R$ {price_check.site_price:.2f}). "
            f"Cupom {coupon_code} não encontrado em páginas públicas — "
            "não é possível confirmar se o cupom está ativo sem testar no checkout."
        )

    return None, CouponStatus.UNKNOWN, (
        f"Não foi possível determinar se o cupom {coupon_code} é válido."
    )
