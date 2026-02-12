#!/usr/bin/env python3
"""Login interativo no Mercado Livre para gerar auth.json.

Uso:
    python scripts/login.py [--email EMAIL] [--auth-file auth.json]

Abre um browser visível, navega à página de login do ML, e espera você
completar o login manualmente (2FA, captcha, etc). Após o login, salva
os cookies em auth.json para uso pelo validador.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path


async def main(email: str | None, auth_file: str) -> None:
    from playwright.async_api import async_playwright

    auth_path = Path(auth_file)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = await browser.new_context(
            viewport={"width": 1366, "height": 768},
            locale="pt-BR",
            timezone_id="America/Sao_Paulo",
        )

        page = await context.new_page()

        # Navegar ao login do ML
        login_url = "https://www.mercadolivre.com.br/jms/mlb/lgz/login"
        await page.goto(login_url, wait_until="domcontentloaded")

        # Pre-preencher email se fornecido
        if email:
            try:
                email_input = page.locator(
                    'input[name="user_id"], input[type="email"]'
                ).first
                await email_input.fill(email)
            except Exception:
                pass  # Usuário digita manualmente

        print()
        print("=" * 60)
        print("  MERCADO LIVRE - LOGIN")
        print("=" * 60)
        print()
        print("  Complete o login no browser que abriu.")
        print("  Resolva 2FA / captcha se necessario.")
        print()
        print("  Quando estiver logado na pagina inicial do ML,")
        print("  volte aqui e pressione ENTER para salvar a sessao.")
        print()
        print("=" * 60)

        input("\n  Pressione ENTER quando o login estiver completo... ")

        # Verificar se realmente logou
        await page.goto(
            "https://myaccount.mercadolivre.com.br/",
            wait_until="domcontentloaded",
        )
        if "/login" in page.url:
            print("\n  ERRO: Voce nao esta logado. Tente novamente.")
            await browser.close()
            sys.exit(1)

        # Salvar sessão
        await context.storage_state(path=str(auth_path))
        print(f"\n  Sessao salva em: {auth_path}")
        print("  Agora inicie o validador com ML_BROWSER_ENABLED=true")

        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Login interativo no ML")
    parser.add_argument("--email", help="Email para pre-preencher no login")
    parser.add_argument(
        "--auth-file",
        default="auth.json",
        help="Caminho para salvar a sessao (padrao: auth.json)",
    )
    args = parser.parse_args()
    asyncio.run(main(args.email, args.auth_file))
