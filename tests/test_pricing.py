"""Testes da verificação de preços."""

from ml_coupon_validator.pricing import verify_prices


class TestVerifyPrices:
    def test_all_prices_match(self):
        result = verify_prices(
            site_price=277.23,
            claimed_original=277.23,
            claimed_final=235.65,
            discount_amount=41.58,
        )
        assert result.math_valid is True
        assert result.price_matches_site is True

    def test_math_does_not_add_up(self):
        result = verify_prices(
            site_price=277.23,
            claimed_original=277.23,
            claimed_final=200.00,  # Errado
            discount_amount=41.58,
        )
        assert result.math_valid is False

    def test_site_price_differs(self):
        result = verify_prices(
            site_price=300.00,  # Preço diferente no site
            claimed_original=277.23,
            claimed_final=235.65,
            discount_amount=41.58,
        )
        assert result.price_matches_site is False

    def test_rounding_tolerance(self):
        result = verify_prices(
            site_price=277.23,
            claimed_original=277.23,
            claimed_final=235.66,  # Diferença de R$ 0.01 (arredondamento)
            discount_amount=41.58,
        )
        assert result.math_valid is True

    def test_missing_prices(self):
        result = verify_prices(site_price=277.23)
        assert result.math_valid is True
        assert result.price_matches_site is True

    def test_difference_calculation(self):
        result = verify_prices(
            site_price=277.23,
            claimed_final=235.65,
        )
        assert result.difference == 41.58
