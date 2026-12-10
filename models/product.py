"""Modelos de dominio para productos e inventario."""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional
import config


class ProductType(str, Enum):
    FRAGRANCE_SEALED = "FRAGRANCE_SEALED"
    FRAGRANCE_DECANT = "FRAGRANCE_DECANT"
    FOOTWEAR = "FOOTWEAR"

    @property
    def display_name(self) -> str:
        if self == ProductType.FRAGRANCE_SEALED:
            return "Perfume Sellado"
        if self == ProductType.FRAGRANCE_DECANT:
            return "Decant (ml)"
        if self == ProductType.FOOTWEAR:
            return "Calzado / Sneaker"
        return self.value


@dataclass
class FootwearSize:
    id: Optional[int]
    product_id: int
    size: str
    stock: int

    @property
    def is_available(self) -> bool:
        return self.stock > 0


@dataclass
class Product:
    id: int
    sku: str
    name: str
    brand: str
    category: ProductType
    unit_price: float
    olfactory_family: str = "N/A"
    stock_units: int = 0
    stock_ml: float = 0.0
    bottle_capacity_ml: Optional[float] = None
    is_active: bool = True
    sizes: List[FootwearSize] = field(default_factory=list)

    @property
    def formatted_price(self) -> str:
        if self.category == ProductType.FRAGRANCE_DECANT:
            return f"${self.unit_price:.2f}/ml"
        return f"${self.unit_price:.2f}"

    @property
    def stock_summary(self) -> str:
        """Resumen legible del inventario disponible según la categoría."""
        if self.category == ProductType.FRAGRANCE_SEALED:
            return f"{self.stock_units} botella{'s' if self.stock_units != 1 else ''}"
        elif self.category == ProductType.FRAGRANCE_DECANT:
            capacity = f" / {self.bottle_capacity_ml:.0f} ml" if self.bottle_capacity_ml else ""
            return f"{self.stock_ml:.1f} ml{capacity}"
        elif self.category == ProductType.FOOTWEAR:
            if not self.sizes:
                return "Sin stock (sin tallas)"
            total_pairs = sum(s.stock for s in self.sizes)
            size_breakdown = ", ".join(f"{s.size}: {s.stock}" for s in self.sizes if s.stock > 0)
            return f"{total_pairs} par{'es' if total_pairs != 1 else ''} ({size_breakdown or 'Agotado'})"
        return "N/D"

    def is_low_stock(self) -> bool:
        """Determina si el producto alcanzó o bajó del umbral de stock bajo."""
        if self.category == ProductType.FRAGRANCE_SEALED:
            return self.stock_units <= config.LOW_STOCK_THRESHOLD_UNITS
        elif self.category == ProductType.FRAGRANCE_DECANT:
            return self.stock_ml <= config.LOW_STOCK_THRESHOLD_ML
        elif self.category == ProductType.FOOTWEAR:
            if not self.sizes:
                return True
            return any(s.stock <= config.LOW_STOCK_THRESHOLD_FOOTWEAR for s in self.sizes)
        return False
