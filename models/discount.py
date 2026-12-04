"""Discount and promotion domain models."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class DiscountType(str, Enum):
    VOLUME_ML = "VOLUME_ML"          # e.g., >= 10ml gets 10% off
    BULK_UNITS = "BULK_UNITS"        # e.g., >= 2 pairs get 5% off
    ORDER_PROMO = "ORDER_PROMO"      # promo code applied to whole order total


@dataclass
class DiscountRule:
    id: Optional[int]
    name: str
    rule_type: DiscountType
    category_target: Optional[str] = None
    min_quantity: float = 1.0
    discount_pct: float = 0.0
    discount_amount: float = 0.0
    promo_code: Optional[str] = None
    is_active: bool = True

    def calculate_line_discount(self, quantity: float, unit_price: float) -> float:
        """Calculates discount amount for a line item if criteria are met."""
        if quantity < self.min_quantity:
            return 0.0
        
        subtotal = quantity * unit_price
        if self.discount_pct > 0:
            return round(subtotal * (self.discount_pct / 100.0), 2)
        if self.discount_amount > 0:
            return min(self.discount_amount, subtotal)
        return 0.0
