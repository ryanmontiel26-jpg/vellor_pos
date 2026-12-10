"""Servicio de gestión de inventario, altas de productos y validación de existencias."""

import math
from typing import List, Optional, Tuple
from models.product import Product, ProductType
from repositories.product_repository import ProductRepository


class InventoryService:
    def __init__(self, product_repo: ProductRepository):
        self.product_repo = product_repo

    def get_catalog(self, category_filter: Optional[ProductType] = None) -> List[Product]:
        """Devuelve el catálogo activo de productos."""
        return self.product_repo.get_all_products(category_filter=category_filter)

    def get_product(self, product_id: int) -> Optional[Product]:
        """Busca un producto por ID."""
        return self.product_repo.get_product_by_id(product_id)

    def register_product(
        self,
        sku: str,
        name: str,
        brand: str,
        category: ProductType,
        unit_price: float,
        olfactory_family: str = "N/A",
        stock_units: int = 0,
        stock_ml: float = 0.0,
        bottle_capacity_ml: Optional[float] = None,
        sizes: Optional[List[Tuple[str, int]]] = None,
    ) -> int:
        """Valida y registra un nuevo producto en el catálogo."""
        if not sku.strip() or not name.strip() or not brand.strip():
            raise ValueError("SKU, nombre y marca son obligatorios.")
        if unit_price <= 0:
            raise ValueError("El precio unitario debe ser mayor a cero.")
        if category != ProductType.FOOTWEAR and not (olfactory_family or "").strip():
            olfactory_family = "N/A"
        if category == ProductType.FOOTWEAR and not (olfactory_family or "").strip():
            olfactory_family = "N/A"
        if self.product_repo.get_product_by_sku(sku):
            raise ValueError(f"Ya existe un producto registrado con el SKU '{sku}'.")

        return self.product_repo.add_product(
            sku=sku,
            name=name,
            brand=brand,
            category=category,
            unit_price=unit_price,
            olfactory_family=olfactory_family,
            stock_units=stock_units,
            stock_ml=stock_ml,
            bottle_capacity_ml=bottle_capacity_ml,
            sizes=sizes,
        )

    def check_item_availability(
        self,
        product: Product,
        quantity: float,
        selected_size: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Valida si la cantidad solicitada está disponible en inventario."""
        if quantity <= 0:
            return False, "La cantidad debe ser mayor que cero."

        latest = self.product_repo.get_product_by_id(product.id)
        if not latest:
            return False, f"El producto '{product.name}' no se encontró en la base de datos."

        if latest.category == ProductType.FRAGRANCE_SEALED:
            int_qty = int(quantity)
            if latest.stock_units < int_qty:
                return (
                    False,
                    f"Botellas insuficientes para '{latest.name}'. Solicitado: {int_qty}, Disponible: {latest.stock_units}.",
                )
            return True, ""

        elif latest.category == ProductType.FRAGRANCE_DECANT:
            if latest.stock_ml < quantity:
                return (
                    False,
                    f"Mililitros insuficientes para '{latest.name}'. Solicitado: {quantity:.1f} ml, Disponible: {latest.stock_ml:.1f} ml.",
                )
            return True, ""

        elif latest.category == ProductType.FOOTWEAR:
            if not selected_size:
                return False, f"Por favor selecciona una talla para '{latest.name}'."

            matching_size = next((s for s in latest.sizes if s.size == selected_size), None)
            if not matching_size:
                return False, f"No se encontró la talla '{selected_size}' para '{latest.name}'."

            int_qty = int(quantity)
            if matching_size.stock < int_qty:
                return (
                    False,
                    f"Pares insuficientes en talla {selected_size} para '{latest.name}'. "
                    f"Solicitado: {int_qty}, Disponible: {matching_size.stock}.",
                )
            return True, ""

        return False, "Categoría de producto desconocida."

    def restock(
        self,
        product_id: int,
        quantity: float,
        size: Optional[str] = None,
    ) -> bool:
        """Reabastece un producto según su categoría."""
        product = self.product_repo.get_product_by_id(product_id)
        if not product:
            raise ValueError(f"No se encontró el producto con ID {product_id}.")

        if product.category == ProductType.FRAGRANCE_SEALED:
            return self.product_repo.restock_sealed_product(product_id, int(quantity))
        elif product.category == ProductType.FRAGRANCE_DECANT:
            return self.product_repo.restock_decant_ml(product_id, float(quantity))
        elif product.category == ProductType.FOOTWEAR:
            if not size:
                raise ValueError("Debes especificar la talla al reabastecer calzado.")
            return self.product_repo.restock_footwear_size(product_id, size, int(quantity))
        return False

    def update_product_price(self, product_id: int, new_price: float) -> Tuple[Product, float]:
        """Valida y actualiza el precio de un producto existente.

        Returns:
            Tuple[Product, float]: (producto_actualizado, precio_anterior)
        """
        try:
            numeric_price = float(new_price)
        except (TypeError, ValueError):
            raise ValueError("Ingresa un precio numérico válido en MXN.")

        if not math.isfinite(numeric_price) or numeric_price <= 0:
            raise ValueError("El nuevo precio debe ser un número positivo mayor a $0.00 MXN.")

        rounded_price = round(numeric_price, 2)
        if rounded_price <= 0:
            raise ValueError("El nuevo precio debe ser al menos $0.01 MXN.")

        existing = self.product_repo.get_product_by_id(product_id)
        if not existing:
            raise ValueError(f"No se encontró el producto con ID {product_id}.")

        previous_price = existing.unit_price
        updated = self.product_repo.update_product_price(product_id, rounded_price)
        if not updated:
            raise ValueError("No se pudo actualizar el precio del producto.")

        refreshed = self.product_repo.get_product_by_id(product_id)
        assert refreshed is not None
        return refreshed, previous_price

    def get_low_stock_alerts(self) -> List[dict]:
        """Devuelve la lista de productos que están por debajo o en el umbral de stock bajo."""
        products = self.product_repo.get_all_products()
        alerts = []
        for p in products:
            if p.is_low_stock():
                alerts.append({
                    "id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "brand": p.brand,
                    "category": p.category.display_name,
                    "stock_summary": p.stock_summary,
                })
        return alerts
