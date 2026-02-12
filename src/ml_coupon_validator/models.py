from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class CouponStatus(str, Enum):
    VALID = "valid"
    EXPIRED = "expired"
    INVALID = "invalid"
    LIMIT_REACHED = "limit_reached"
    UNKNOWN = "unknown"
    ERROR = "error"


class ParsedMessage(BaseModel):
    product_name: str | None = None
    original_price: float | None = None
    discount_amount: float | None = None
    discount_percent: float | None = None
    final_price: float | None = None
    coupon_codes: list[str] = Field(default_factory=list)
    product_url: str | None = None
    store_name: str | None = None
    store_sales: str | None = None


class ResolvedURL(BaseModel):
    original_url: str
    final_url: str
    item_id: str | None = None


class ProductInfo(BaseModel):
    item_id: str
    title: str
    current_price: float
    original_price: float | None = None
    base_price: float | None = None
    currency: str = "BRL"
    available_quantity: int = 0
    status: str = "active"
    seller_id: int | None = None
    permalink: str | None = None
    has_promotion: bool = False
    promotion_discount_percent: float | None = None


class PriceVerification(BaseModel):
    math_valid: bool
    price_matches_site: bool
    site_price: float
    claimed_original: float | None = None
    claimed_final: float | None = None
    difference: float | None = None


class CouponInfo(BaseModel):
    code: str
    found_on_page: bool = False
    page_url: str | None = None
    description: str | None = None
    min_purchase: float | None = None
    max_discount: float | None = None
    valid_until: str | None = None


class ValidationRequest(BaseModel):
    message: str | None = None
    product_url: str | None = None
    coupon_code: str | None = None
    original_price: float | None = None
    final_price: float | None = None


class BrowserCheckoutResult(BaseModel):
    tested: bool = False
    coupon_accepted: bool | None = None
    checkout_price: float | None = None
    error_message: str | None = None


class ValidationResponse(BaseModel):
    valid: bool | None = None
    status: CouponStatus = CouponStatus.UNKNOWN
    coupon_code: str | None = None
    product: ProductInfo | None = None
    price_check: PriceVerification | None = None
    coupon_info: CouponInfo | None = None
    browser_checkout: BrowserCheckoutResult | None = None
    validation_method: str = "public_api"
    validated_at: datetime = Field(default_factory=datetime.utcnow)
    message: str = ""
    parsed: ParsedMessage | None = None


class HealthResponse(BaseModel):
    status: str = "ok"
    api_configured: bool = True
    browser_enabled: bool = False
    browser_ready: bool = False
