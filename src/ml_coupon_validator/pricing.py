"""Verificação de preços e cálculos de desconto."""

from __future__ import annotations

from .models import PriceVerification


def verify_prices(
    site_price: float,
    claimed_original: float | None = None,
    claimed_final: float | None = None,
    discount_amount: float | None = None,
    tolerance: float = 0.10,
) -> PriceVerification:
    """Verifica se os preços da mensagem batem com o preço do site.

    Args:
        site_price: Preço atual do produto na API do ML.
        claimed_original: Preço original alegado na mensagem (linha "De:").
        claimed_final: Preço final alegado na mensagem (com cupom).
        discount_amount: Valor do desconto alegado.
        tolerance: Tolerância em R$ para arredondamentos.

    Returns:
        PriceVerification com os resultados das comparações.
    """
    # Verifica se a matemática do desconto bate
    math_valid = True
    if claimed_original is not None and claimed_final is not None and discount_amount is not None:
        expected_final = claimed_original - discount_amount
        math_valid = abs(expected_final - claimed_final) <= tolerance

    # Verifica se o preço do site bate com o preço original da mensagem
    price_matches_site = True
    if claimed_original is not None:
        price_matches_site = abs(site_price - claimed_original) <= tolerance

    difference = None
    if claimed_final is not None:
        difference = round(site_price - claimed_final, 2)

    return PriceVerification(
        math_valid=math_valid,
        price_matches_site=price_matches_site,
        site_price=site_price,
        claimed_original=claimed_original,
        claimed_final=claimed_final,
        difference=difference,
    )
