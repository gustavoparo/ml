"""Parser para mensagens promocionais de grupos de ofertas do Mercado Livre."""

from __future__ import annotations

import re
import unicodedata

from .models import ParsedMessage


def _strip_emojis(text: str) -> str:
    """Remove emojis e caracteres especiais Unicode, mantendo texto normal."""
    return "".join(
        ch for ch in text
        if unicodedata.category(ch) not in ("So", "Sk")
        or ch in ("+", "-", "=", "%", "$")
    ).strip()


def _parse_brl(value: str) -> float | None:
    """Converte string de valor em BRL para float.

    Suporta ambos formatos:
      - Brasileiro: R$ 1.234,56 (ponto = milhar, vírgula = decimal)
      - Alternativo: R$ 1,234.56 (vírgula = milhar, ponto = decimal)
    """
    if not value:
        return None
    cleaned = value.replace("R$", "").replace(" ", "").strip()
    if not cleaned:
        return None
    # Se tem vírgula E ponto, decide pelo formato
    if "," in cleaned and "." in cleaned:
        last_comma = cleaned.rfind(",")
        last_dot = cleaned.rfind(".")
        if last_comma > last_dot:
            # Formato brasileiro: 1.234,56
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            # Formato US: 1,234.56
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        # Só vírgula: pode ser decimal (277,23) ou milhar (1,234)
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_message(text: str) -> ParsedMessage:
    """Extrai informações estruturadas de uma mensagem promocional."""
    lines = text.strip().split("\n")
    result = ParsedMessage()

    # Extrair nome do produto (primeira linha com conteúdo útil)
    for line in lines:
        clean = _strip_emojis(line).strip()
        if clean and not any(
            kw in clean.upper()
            for kw in ["DE:", "DESCONTO", "PREÇO", "CUPOM", "CUPONS", "LOJA", "VENDA", "COMPRAR",
                        "NOTA:", "ACORDES", "LINK", "http"]
        ):
            result.product_name = clean
            break

    # Extrair preço original (linha com "De:")
    for line in lines:
        if re.search(r"(?:de|por)\s*:?\s*R\$", line, re.IGNORECASE):
            match = re.search(r"R\$\s*([\d.,]+)", line)
            if match and result.original_price is None:
                result.original_price = _parse_brl(match.group(1))

    # Extrair desconto do cupom
    for line in lines:
        if re.search(r"desconto.*cupom|cupom.*desconto", line, re.IGNORECASE):
            amount_match = re.search(r"-?\s*R\$\s*([\d.,]+)", line)
            if amount_match:
                result.discount_amount = _parse_brl(amount_match.group(1))
            pct_match = re.search(r"(\d+(?:[.,]\d+)?)\s*%", line)
            if pct_match:
                result.discount_percent = float(pct_match.group(1).replace(",", "."))

    # Extrair preço final
    for line in lines:
        upper = line.upper()
        if "PREÇO FINAL" in upper or "PRECO FINAL" in upper or "PREÇO COM CUPOM" in upper:
            match = re.search(r"R\$\s*([\d.,]+)", line)
            if match:
                result.final_price = _parse_brl(match.group(1))

    # Extrair código(s) do cupom
    for line in lines:
        upper = line.upper()
        if "CUPONS:" in upper or "CUPOM:" in upper:
            # Pega tudo após "Cupons:" ou "Cupom:"
            match = re.search(r"cup[oõ][nm]s?\s*:\s*(.+)", line, re.IGNORECASE)
            if match:
                raw = _strip_emojis(match.group(1)).strip()
                # Cupons podem estar separados por vírgula, " e ", " + "
                codes = re.split(r"[,+]|\s+e\s+", raw)
                result.coupon_codes = [c.strip().upper() for c in codes if c.strip()]

    # Extrair URL do produto
    for line in lines:
        match = re.search(r"(https?://[^\s]+)", line)
        if match:
            url = match.group(1)
            if "mercadoli" in url.lower() or "mercadol" in url.lower():
                result.product_url = url
                break

    # Extrair nome da loja (ignora linhas que contêm "vendas")
    for line in lines:
        if re.search(r"loja\s*:", line, re.IGNORECASE) and not re.search(
            r"vendas?", line, re.IGNORECASE
        ):
            match = re.search(r"loja\s*:\s*(.+)", line, re.IGNORECASE)
            if match:
                result.store_name = _strip_emojis(match.group(1)).strip()

    # Extrair vendas da loja
    for line in lines:
        if re.search(r"vendas?\s*(da|do)?\s*loja", line, re.IGNORECASE):
            match = re.search(r":\s*(.+)", line)
            if match:
                result.store_sales = _strip_emojis(match.group(1)).strip()

    return result
