"""Validador via automação de browser — testa cupom no checkout real do ML.

Usa Playwright para:
1. Navegar à página do produto
2. Clicar "Comprar agora"
3. Aplicar o cupom no checkout
4. Ler se foi aceito/rejeitado e o preço final
5. Limpar o carrinho

Requer:
- pip install playwright && playwright install chromium
- auth.json com sessão de login (gerar via scripts/login.py)
- ML_BROWSER_ENABLED=true
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from ..config import settings
from ..models import CouponStatus

if TYPE_CHECKING:
    from playwright.async_api import Browser, BrowserContext, Page, Playwright

logger = logging.getLogger(__name__)

AUTH_STATE_PATH = Path(settings.browser_auth_state_path)

_instance: BrowserValidator | None = None


@dataclass
class BrowserValidationResult:
    """Resultado de uma validação de cupom via browser."""

    success: bool
    status: CouponStatus
    message: str
    discounted_price: float | None = None
    error_text: str | None = None


_STEALTH_JS = """
// Override navigator.webdriver
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
// Override chrome runtime
window.chrome = { runtime: {} };
// Override permissions
const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) =>
    parameters.name === 'notifications'
        ? Promise.resolve({ state: Notification.permission })
        : originalQuery(parameters);
// Override plugins length
Object.defineProperty(navigator, 'plugins', {
    get: () => [1, 2, 3, 4, 5],
});
// Override languages
Object.defineProperty(navigator, 'languages', {
    get: () => ['pt-BR', 'pt', 'en-US', 'en'],
});
"""


class BrowserValidator:
    """Singleton que gerencia o browser Playwright para validação de cupons."""

    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._lock = asyncio.Lock()
        self._checkout_semaphore = asyncio.Semaphore(1)
        self._initialized = False

    # --- Lifecycle ---

    async def initialize(self) -> None:
        """Lança Chromium e carrega sessão autenticada."""
        async with self._lock:
            if self._initialized:
                return

            from playwright.async_api import async_playwright

            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=settings.browser_headless,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )

            storage_state = str(AUTH_STATE_PATH) if AUTH_STATE_PATH.exists() else None
            self._context = await self._browser.new_context(
                storage_state=storage_state,
                viewport={"width": 1366, "height": 768},
                user_agent=(
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                locale="pt-BR",
                timezone_id="America/Sao_Paulo",
            )
            await self._context.add_init_script(_STEALTH_JS)
            self._initialized = True
            logger.info("Browser inicializado (auth_state=%s)", storage_state)

    async def shutdown(self) -> None:
        """Fecha browser e libera recursos."""
        async with self._lock:
            if self._context:
                await self._context.close()
            if self._browser:
                await self._browser.close()
            if self._playwright:
                await self._playwright.stop()
            self._context = None
            self._browser = None
            self._playwright = None
            self._initialized = False
            logger.info("Browser encerrado")

    # --- Validação principal ---

    async def validate_coupon(
        self,
        product_url: str,
        coupon_code: str,
        expected_price: float | None = None,
    ) -> BrowserValidationResult:
        """Testa um cupom no checkout real do ML."""
        if not self._initialized:
            await self.initialize()

        async with self._checkout_semaphore:
            page = await self._context.new_page()
            try:
                return await self._do_checkout_flow(
                    page, product_url, coupon_code, expected_price
                )
            except Exception as exc:
                logger.error("Erro na validação via browser: %s", exc, exc_info=True)
                return BrowserValidationResult(
                    success=False,
                    status=CouponStatus.ERROR,
                    message=f"Erro na validação via browser: {exc}",
                )
            finally:
                await self._cleanup_cart(page)
                await page.close()

    async def _do_checkout_flow(
        self,
        page: Page,
        product_url: str,
        coupon_code: str,
        expected_price: float | None,
    ) -> BrowserValidationResult:
        """Executa o fluxo completo de checkout para testar um cupom."""

        # 1. Navegar à página do produto
        logger.info("Navegando para: %s", product_url)
        await page.goto(product_url, wait_until="domcontentloaded", timeout=30000)
        await _random_delay(1.0, 2.5)

        # Verificar se sessão expirou
        if "/login" in page.url or "/noindex/snf" in page.url:
            logger.warning("Sessão expirada — redirecionado para login")
            return BrowserValidationResult(
                success=False,
                status=CouponStatus.ERROR,
                message="Sessão expirada. Execute scripts/login.py novamente.",
            )

        # 2. Clicar "Comprar agora"
        buy_btn = await _find_element(page, _BUY_BUTTON_SELECTORS)
        if not buy_btn:
            return BrowserValidationResult(
                success=False,
                status=CouponStatus.ERROR,
                message="Botão 'Comprar agora' não encontrado na página.",
            )

        logger.info("Clicando 'Comprar agora'")
        await buy_btn.click()
        await _random_delay(2.0, 4.0)
        await page.wait_for_load_state("domcontentloaded", timeout=30000)

        # 3. Tratar páginas intermediárias (quantidade, frete)
        await _handle_intermediate_pages(page)

        # Verificar sessão novamente (checkout pode redirecionar)
        if "/login" in page.url:
            return BrowserValidationResult(
                success=False,
                status=CouponStatus.ERROR,
                message="Sessão expirada ao entrar no checkout. Execute scripts/login.py.",
            )

        # 4. Encontrar e aplicar o cupom
        return await self._apply_coupon(page, coupon_code)

    async def _apply_coupon(
        self, page: Page, coupon_code: str
    ) -> BrowserValidationResult:
        """Encontra o campo de cupom, digita o código e lê o resultado."""

        # Tentar achar o input de cupom diretamente
        coupon_input = await _find_element(page, _COUPON_INPUT_SELECTORS)

        # Se não achou, tentar clicar em um trigger para revelar
        if not coupon_input:
            trigger = await _find_element(page, _COUPON_TRIGGER_SELECTORS)
            if trigger:
                await trigger.click()
                await _random_delay(0.5, 1.5)
                coupon_input = await _find_element(page, _COUPON_INPUT_SELECTORS)

        if not coupon_input:
            return BrowserValidationResult(
                success=False,
                status=CouponStatus.ERROR,
                message="Campo de cupom não encontrado no checkout.",
            )

        # Digitar o cupom
        logger.info("Digitando cupom: %s", coupon_code)
        await coupon_input.click()
        await _random_delay(0.3, 0.8)
        await coupon_input.fill("")
        await coupon_input.type(coupon_code, delay=random.randint(50, 150))
        await _random_delay(0.5, 1.0)

        # Submeter
        apply_btn = await _find_element(page, _APPLY_BUTTON_SELECTORS)
        if apply_btn:
            await apply_btn.click()
        else:
            await coupon_input.press("Enter")

        # Esperar resultado
        await _random_delay(2.0, 4.0)
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass  # networkidle pode dar timeout, mas o resultado pode já estar lá

        return await _read_coupon_result(page, coupon_code)

    async def _cleanup_cart(self, page: Page) -> None:
        """Remove itens do carrinho para não poluir."""
        try:
            logger.info("Limpando carrinho")
            await page.goto(
                "https://www.mercadolivre.com.br/gz/cart/v2",
                wait_until="domcontentloaded",
                timeout=20000,
            )
            await _random_delay(1.0, 2.0)

            for selector in _DELETE_ITEM_SELECTORS:
                try:
                    buttons = page.locator(selector)
                    count = await buttons.count()
                    for i in range(count):
                        await buttons.nth(i).click()
                        await _random_delay(0.5, 1.5)
                except Exception:
                    continue
        except Exception as exc:
            logger.warning("Falha ao limpar carrinho: %s", exc)

    async def save_session(self) -> None:
        """Salva estado atual da sessão para reutilizar."""
        if self._context:
            await self._context.storage_state(path=str(AUTH_STATE_PATH))
            logger.info("Sessão salva em %s", AUTH_STATE_PATH)

    async def is_logged_in(self) -> bool:
        """Verifica se a sessão ainda está autenticada."""
        if not self._initialized:
            return False
        page = await self._context.new_page()
        try:
            await page.goto(
                "https://myaccount.mercadolivre.com.br/",
                wait_until="domcontentloaded",
                timeout=15000,
            )
            return "/login" not in page.url
        except Exception:
            return False
        finally:
            await page.close()


# --- Seletores ---
# Ordenados do mais específico ao mais genérico. Manutenção: atualizar quando
# o ML mudar o layout.

_BUY_BUTTON_SELECTORS = [
    'button:has-text("Comprar agora")',
    'a:has-text("Comprar agora")',
    'button:has-text("Adicionar ao carrinho")',
    'a:has-text("Adicionar ao carrinho")',
    ".ui-pdp-action--primary .andes-button",
    "[data-testid='action-primary'] button",
    "form.ui-pdp-actions__container button.andes-button--loud",
]

_COUPON_TRIGGER_SELECTORS = [
    'button:has-text("cupom")',
    'a:has-text("cupom")',
    'span:has-text("Insira seu cupom")',
    'button:has-text("Insira seu cupom")',
    '[data-testid="coupon-trigger"]',
    'a:has-text("Adicionar cupom")',
    'button:has-text("Adicionar cupom")',
]

_COUPON_INPUT_SELECTORS = [
    'input[placeholder*="cupom" i]',
    'input[placeholder*="coupon" i]',
    'input[name*="coupon" i]',
    'input[name*="cupom" i]',
    'input[data-testid*="coupon" i]',
    'input[aria-label*="cupom" i]',
    ".coupon-input input",
    '[data-testid="coupon-input"] input',
]

_APPLY_BUTTON_SELECTORS = [
    'button:has-text("Aplicar")',
    'button:has-text("Usar cupom")',
    '[data-testid="coupon-apply"]',
    'form:has(input[placeholder*="cupom" i]) button[type="submit"]',
]

_DELETE_ITEM_SELECTORS = [
    'button:has-text("Excluir")',
    'button:has-text("Remover")',
    '[data-testid="delete-item"]',
    'button[aria-label*="Excluir"]',
    'button[aria-label*="Remover"]',
]

_SUCCESS_PATTERNS = [
    "cupom aplicado",
    "cupom adicionado",
    "desconto aplicado",
    "desconto do cupom",
]

_ERROR_PATTERNS: dict[str, CouponStatus] = {
    "cupom expirado": CouponStatus.EXPIRED,
    "cupom vencido": CouponStatus.EXPIRED,
    "cupom não é válido": CouponStatus.INVALID,
    "cupom inválido": CouponStatus.INVALID,
    "não existe": CouponStatus.INVALID,
    "não encontrado": CouponStatus.INVALID,
    "limite atingido": CouponStatus.LIMIT_REACHED,
    "já foi utilizado": CouponStatus.LIMIT_REACHED,
    "já utilizou": CouponStatus.LIMIT_REACHED,
    "esgotado": CouponStatus.LIMIT_REACHED,
    "não aplicável": CouponStatus.INVALID,
    "valor mínimo": CouponStatus.INVALID,
    "compra mínima": CouponStatus.INVALID,
}

_PRICE_SELECTORS = [
    '[data-testid="total-amount"]',
    ".total-summary .price",
    ".order-summary__total",
]

_ERROR_MESSAGE_SELECTORS = [
    ".coupon-error",
    '[data-testid="coupon-error"]',
    ".andes-message--error",
    ".andes-form-control__message--error",
    '[role="alert"]',
]


# --- Funções auxiliares ---


async def _find_element(page: Page, selectors: list[str]):
    """Tenta encontrar um elemento usando uma lista de seletores."""
    for selector in selectors:
        try:
            element = page.locator(selector).first
            if await element.is_visible(timeout=2000):
                return element
        except Exception:
            continue
    return None


async def _handle_intermediate_pages(page: Page) -> None:
    """Trata páginas intermediárias (quantidade, frete, etc)."""
    await _random_delay(1.0, 2.0)
    for selector in [
        'button:has-text("Continuar")',
        'button:has-text("Seguir")',
        'button:has-text("Confirmar")',
    ]:
        try:
            btn = page.locator(selector).first
            if await btn.is_visible(timeout=2000):
                await btn.click()
                await _random_delay(1.5, 3.0)
                await page.wait_for_load_state("domcontentloaded", timeout=20000)
                break
        except Exception:
            continue


async def _read_coupon_result(page: Page, coupon_code: str) -> BrowserValidationResult:
    """Interpreta o resultado após aplicar o cupom."""
    content = await page.content()
    text_lower = content.lower()

    # Checar sucesso
    for pattern in _SUCCESS_PATTERNS:
        if pattern in text_lower:
            price = await _extract_price(page)
            return BrowserValidationResult(
                success=True,
                status=CouponStatus.VALID,
                message=f"Cupom {coupon_code} aplicado com sucesso no checkout.",
                discounted_price=price,
            )

    # Checar também com o código do cupom
    if f"cupom {coupon_code.lower()}" in text_lower:
        # Pode ser sucesso se o nome do cupom aparece como aplicado
        price = await _extract_price(page)
        if price:
            return BrowserValidationResult(
                success=True,
                status=CouponStatus.VALID,
                message=f"Cupom {coupon_code} encontrado como aplicado no checkout.",
                discounted_price=price,
            )

    # Checar erros
    for pattern, status in _ERROR_PATTERNS.items():
        if pattern in text_lower:
            error_msg = await _extract_error_message(page)
            return BrowserValidationResult(
                success=False,
                status=status,
                message=f"Cupom {coupon_code} rejeitado: {error_msg or pattern}",
                error_text=error_msg,
            )

    # Resultado ambíguo
    return BrowserValidationResult(
        success=False,
        status=CouponStatus.UNKNOWN,
        message=(
            f"Não foi possível interpretar o resultado do cupom {coupon_code}. "
            "O layout do checkout pode ter mudado."
        ),
    )


async def _extract_price(page: Page) -> float | None:
    """Tenta extrair o preço total do checkout."""
    for selector in _PRICE_SELECTORS:
        try:
            el = page.locator(selector).first
            if await el.is_visible(timeout=1500):
                text = await el.text_content()
                if text:
                    # Limpa e converte: "R$ 235,65" → 235.65
                    cleaned = text.replace("R$", "").replace(" ", "").strip()
                    # Formato BR: ponto é milhar, vírgula é decimal
                    if "," in cleaned and "." in cleaned:
                        cleaned = cleaned.replace(".", "").replace(",", ".")
                    elif "," in cleaned:
                        cleaned = cleaned.replace(",", ".")
                    match = re.search(r"[\d.]+", cleaned)
                    if match:
                        return float(match.group())
        except Exception:
            continue
    return None


async def _extract_error_message(page: Page) -> str | None:
    """Tenta extrair a mensagem de erro do cupom."""
    for selector in _ERROR_MESSAGE_SELECTORS:
        try:
            el = page.locator(selector).first
            if await el.is_visible(timeout=1500):
                return await el.text_content()
        except Exception:
            continue
    return None


async def _random_delay(min_sec: float, max_sec: float) -> None:
    """Pausa aleatória para parecer humano."""
    await asyncio.sleep(random.uniform(min_sec, max_sec))


# --- Funções públicas (chamadas pelo orquestrador) ---


async def get_browser_validator() -> BrowserValidator:
    """Retorna o singleton BrowserValidator (cria se não existir)."""
    global _instance
    if _instance is None:
        _instance = BrowserValidator()
        await _instance.initialize()
    return _instance


async def shutdown_browser_validator() -> None:
    """Encerra o singleton."""
    global _instance
    if _instance is not None:
        await _instance.shutdown()
        _instance = None


async def validate_coupon_via_browser(
    product_url: str,
    coupon_code: str,
    expected_price: float | None = None,
) -> BrowserValidationResult:
    """Valida um cupom via browser — chamada pelo orquestrador."""
    validator = await get_browser_validator()
    return await validator.validate_coupon(product_url, coupon_code, expected_price)
