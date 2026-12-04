"""Modelos de dominio para ventas, artículos en carrito y métodos de pago."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional
from models.product import Product


class PaymentMethod(str, Enum):
    CASH = "CASH"
    CARD = "CARD"
    TRANSFER = "TRANSFER"
    INSTALLMENTS = "INSTALLMENTS"

    @property
    def display_name(self) -> str:
        if self == PaymentMethod.CASH:
            return "Efectivo"
        if self == PaymentMethod.CARD:
            return "Tarjeta"
        if self == PaymentMethod.TRANSFER:
            return "Transferencia"
        if self == PaymentMethod.INSTALLMENTS:
            return "A meses"
        return self.value


@dataclass
class CartItem:
    product: Product
    variant_info: str
    quantity: float
    unit_price: float
    selected_size: Optional[str] = None
    line_discount: float = 0.0

    @property
    def line_subtotal(self) -> float:
        return round(self.quantity * self.unit_price, 2)

    @property
    def line_total(self) -> float:
        return max(0.0, round(self.line_subtotal - self.line_discount, 2))


@dataclass
class SaleItem:
    id: Optional[int]
    sale_id: Optional[int]
    product_id: int
    category: str
    product_name: str
    variant_info: str
    quantity: float
    unit_price: float
    line_subtotal: float
    line_discount: float
    line_total: float


@dataclass
class Sale:
    id: Optional[int]
    receipt_number: str
    subtotal: float
    discount_total: float
    final_total: float
    payment_method: PaymentMethod
    surcharge_total: float = 0.0
    installment_months: Optional[int] = None
    monthly_payment: Optional[float] = None
    promo_code: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
    items: List[SaleItem] = field(default_factory=list)
