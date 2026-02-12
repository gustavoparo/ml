"""Testes do parser de mensagens promocionais."""

from ml_coupon_validator.parser import _parse_brl, parse_message


class TestParseBRL:
    def test_format_with_dot_decimal(self):
        assert _parse_brl("277.23") == 277.23

    def test_format_with_comma_decimal(self):
        assert _parse_brl("277,23") == 277.23

    def test_format_brazilian_thousands(self):
        assert _parse_brl("1.234,56") == 1234.56

    def test_format_us_thousands(self):
        assert _parse_brl("1,234.56") == 1234.56

    def test_with_currency_symbol(self):
        assert _parse_brl("R$ 277.23") == 277.23

    def test_with_currency_symbol_comma(self):
        assert _parse_brl("R$ 277,23") == 277.23

    def test_empty_string(self):
        assert _parse_brl("") is None

    def test_none(self):
        assert _parse_brl(None) is None

    def test_integer(self):
        assert _parse_brl("100") == 100.0


class TestParseMessage:
    SAMPLE_MESSAGE = """✨ RASASI HAWAS FOR HER 100ML

❌ De: R$ 277.23
💲 Desconto CUPOM: -R$ 41.58 (14% OFF)

 ✅ PREÇO FINAL: R$ 235.65 ✅

🎟️ Cupons: OFERTADEHOJE
(Digite o CUPOM no Carrinho!)

🏪 Loja: mimportz
📦 Vendas da Loja: + de 100
(Confira a LOJA Antes de Comprar!)

🔗 Comprar Agora: https://mercadolivre.com/sec/2mVwuPZ

📄 Acordes & Pirâmide Olfativa: https://www.fragrantica.com.br/perfume/Rasasi/Hawas-for-Her-67146.html

📱 Nota: Para uma melhor experiência, verifique os avisos na descrição do grupo."""

    def test_product_name(self):
        parsed = parse_message(self.SAMPLE_MESSAGE)
        assert parsed.product_name == "RASASI HAWAS FOR HER 100ML"

    def test_original_price(self):
        parsed = parse_message(self.SAMPLE_MESSAGE)
        assert parsed.original_price == 277.23

    def test_discount_amount(self):
        parsed = parse_message(self.SAMPLE_MESSAGE)
        assert parsed.discount_amount == 41.58

    def test_discount_percent(self):
        parsed = parse_message(self.SAMPLE_MESSAGE)
        assert parsed.discount_percent == 14.0

    def test_final_price(self):
        parsed = parse_message(self.SAMPLE_MESSAGE)
        assert parsed.final_price == 235.65

    def test_coupon_code(self):
        parsed = parse_message(self.SAMPLE_MESSAGE)
        assert parsed.coupon_codes == ["OFERTADEHOJE"]

    def test_product_url(self):
        parsed = parse_message(self.SAMPLE_MESSAGE)
        assert parsed.product_url == "https://mercadolivre.com/sec/2mVwuPZ"

    def test_store_name(self):
        parsed = parse_message(self.SAMPLE_MESSAGE)
        assert parsed.store_name == "mimportz"

    def test_store_sales(self):
        parsed = parse_message(self.SAMPLE_MESSAGE)
        assert parsed.store_sales == "+ de 100"

    def test_comma_decimal_prices(self):
        msg = """✨ Fone Bluetooth JBL Tune 520BT

❌ De: R$ 199,90
💲 Desconto CUPOM: -R$ 30,00 (15% OFF)

 ✅ PREÇO FINAL: R$ 169,90 ✅

🎟️ Cupons: ELETRO15

🔗 Comprar Agora: https://mercadolivre.com/sec/abc123"""
        parsed = parse_message(msg)
        assert parsed.original_price == 199.90
        assert parsed.discount_amount == 30.00
        assert parsed.final_price == 169.90
        assert parsed.coupon_codes == ["ELETRO15"]

    def test_multiple_coupons(self):
        msg = """✨ Kit Camisetas

❌ De: R$ 89,99
💲 Desconto CUPOM: -R$ 13,50 (15% OFF)

 ✅ PREÇO FINAL: R$ 76,49 ✅

🎟️ Cupons: MODA15, EXTRA5

🔗 Comprar Agora: https://mercadolivre.com/sec/xyz789"""
        parsed = parse_message(msg)
        assert parsed.coupon_codes == ["MODA15", "EXTRA5"]

    def test_empty_message(self):
        parsed = parse_message("")
        assert parsed.product_name is None
        assert parsed.coupon_codes == []
        assert parsed.product_url is None
