"""Testes do browser validator (com Playwright mockado)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ml_coupon_validator.models import CouponStatus


class TestBrowserValidationResult:
    def test_success_result(self):
        from ml_coupon_validator.validators.browser import BrowserValidationResult

        result = BrowserValidationResult(
            success=True,
            status=CouponStatus.VALID,
            message="Cupom aplicado",
            discounted_price=235.65,
        )
        assert result.success is True
        assert result.status == CouponStatus.VALID
        assert result.discounted_price == 235.65

    def test_expired_result(self):
        from ml_coupon_validator.validators.browser import BrowserValidationResult

        result = BrowserValidationResult(
            success=False,
            status=CouponStatus.EXPIRED,
            message="Cupom expirado",
            error_text="O cupom expirou",
        )
        assert result.success is False
        assert result.status == CouponStatus.EXPIRED
        assert result.error_text == "O cupom expirou"

    def test_error_result(self):
        from ml_coupon_validator.validators.browser import BrowserValidationResult

        result = BrowserValidationResult(
            success=False,
            status=CouponStatus.ERROR,
            message="Sessão expirada",
        )
        assert result.status == CouponStatus.ERROR


class TestReadCouponResult:
    """Testa a interpretação do HTML de resultado do cupom."""

    @pytest.mark.asyncio
    async def test_success_cupom_aplicado(self):
        from ml_coupon_validator.validators.browser import _read_coupon_result

        page = AsyncMock()
        page.content.return_value = '<div>Cupom aplicado com sucesso!</div>'

        # Mock _extract_price para retornar um preço
        with patch(
            "ml_coupon_validator.validators.browser._extract_price",
            new_callable=AsyncMock,
            return_value=235.65,
        ):
            result = await _read_coupon_result(page, "OFERTADEHOJE")

        assert result.success is True
        assert result.status == CouponStatus.VALID
        assert result.discounted_price == 235.65

    @pytest.mark.asyncio
    async def test_expired_cupom(self):
        from ml_coupon_validator.validators.browser import _read_coupon_result

        page = AsyncMock()
        page.content.return_value = '<div class="error">Cupom expirado</div>'

        with patch(
            "ml_coupon_validator.validators.browser._extract_error_message",
            new_callable=AsyncMock,
            return_value="O cupom expirou em 01/01/2026",
        ):
            result = await _read_coupon_result(page, "VENCIDO123")

        assert result.success is False
        assert result.status == CouponStatus.EXPIRED

    @pytest.mark.asyncio
    async def test_invalid_cupom(self):
        from ml_coupon_validator.validators.browser import _read_coupon_result

        page = AsyncMock()
        page.content.return_value = '<div>Cupom inválido</div>'

        with patch(
            "ml_coupon_validator.validators.browser._extract_error_message",
            new_callable=AsyncMock,
            return_value=None,
        ):
            result = await _read_coupon_result(page, "INVALIDO")

        assert result.success is False
        assert result.status == CouponStatus.INVALID

    @pytest.mark.asyncio
    async def test_limit_reached(self):
        from ml_coupon_validator.validators.browser import _read_coupon_result

        page = AsyncMock()
        page.content.return_value = '<div>Limite atingido para este cupom</div>'

        with patch(
            "ml_coupon_validator.validators.browser._extract_error_message",
            new_callable=AsyncMock,
            return_value="Limite atingido",
        ):
            result = await _read_coupon_result(page, "LIMITADO")

        assert result.success is False
        assert result.status == CouponStatus.LIMIT_REACHED

    @pytest.mark.asyncio
    async def test_unknown_result(self):
        from ml_coupon_validator.validators.browser import _read_coupon_result

        page = AsyncMock()
        page.content.return_value = '<div>Algo inesperado aconteceu</div>'

        result = await _read_coupon_result(page, "QUALQUER")
        assert result.success is False
        assert result.status == CouponStatus.UNKNOWN

    @pytest.mark.asyncio
    async def test_min_purchase_error(self):
        from ml_coupon_validator.validators.browser import _read_coupon_result

        page = AsyncMock()
        page.content.return_value = '<div>Valor mínimo de compra não atingido</div>'

        with patch(
            "ml_coupon_validator.validators.browser._extract_error_message",
            new_callable=AsyncMock,
            return_value="Valor mínimo de compra não atingido",
        ):
            result = await _read_coupon_result(page, "MINIMO50")

        assert result.success is False
        assert result.status == CouponStatus.INVALID

    @pytest.mark.asyncio
    async def test_desconto_aplicado(self):
        from ml_coupon_validator.validators.browser import _read_coupon_result

        page = AsyncMock()
        page.content.return_value = '<div>Desconto aplicado: -R$ 41,58</div>'

        with patch(
            "ml_coupon_validator.validators.browser._extract_price",
            new_callable=AsyncMock,
            return_value=235.65,
        ):
            result = await _read_coupon_result(page, "OFERTA10")

        assert result.success is True
        assert result.status == CouponStatus.VALID


class TestSelectorLists:
    """Verifica que as listas de seletores estão definidas corretamente."""

    def test_buy_button_selectors_not_empty(self):
        from ml_coupon_validator.validators.browser import _BUY_BUTTON_SELECTORS
        assert len(_BUY_BUTTON_SELECTORS) > 0

    def test_coupon_input_selectors_not_empty(self):
        from ml_coupon_validator.validators.browser import _COUPON_INPUT_SELECTORS
        assert len(_COUPON_INPUT_SELECTORS) > 0

    def test_apply_button_selectors_not_empty(self):
        from ml_coupon_validator.validators.browser import _APPLY_BUTTON_SELECTORS
        assert len(_APPLY_BUTTON_SELECTORS) > 0

    def test_error_patterns_not_empty(self):
        from ml_coupon_validator.validators.browser import _ERROR_PATTERNS
        assert len(_ERROR_PATTERNS) > 0

    def test_success_patterns_not_empty(self):
        from ml_coupon_validator.validators.browser import _SUCCESS_PATTERNS
        assert len(_SUCCESS_PATTERNS) > 0
