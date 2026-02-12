"""Testes do resolver de URLs."""

from ml_coupon_validator.resolver import extract_item_id


class TestExtractItemId:
    def test_standard_url(self):
        url = "https://produto.mercadolivre.com.br/MLB-1234567-titulo-do-produto-_JM"
        assert extract_item_id(url) == "MLB1234567"

    def test_url_without_dash(self):
        url = "https://produto.mercadolivre.com.br/MLB1234567-titulo-_JM"
        assert extract_item_id(url) == "MLB1234567"

    def test_catalog_url(self):
        url = "https://www.mercadolivre.com.br/produto/p/MLB12345678"
        assert extract_item_id(url) == "MLB12345678"

    def test_no_item_id(self):
        url = "https://www.mercadolivre.com.br/ofertas"
        assert extract_item_id(url) is None

    def test_short_url(self):
        url = "https://mercadolivre.com/sec/2mVwuPZ"
        assert extract_item_id(url) is None

    def test_lowercase_mlb(self):
        url = "https://produto.mercadolivre.com.br/mlb-9876543-teste-_JM"
        assert extract_item_id(url) == "MLB9876543"
