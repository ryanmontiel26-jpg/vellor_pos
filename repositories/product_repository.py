"""Repositorio de productos e inventario con persistencia en SQLite."""

import sqlite3
from typing import List, Optional, Tuple, Union
from pathlib import Path
from config import DATABASE_PATH
from database.connection import get_connection
from models.product import Product, ProductType, FootwearSize
from models.discount import DiscountRule, DiscountType


class ProductRepository:
    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        self.db_path = db_path or DATABASE_PATH

    def get_all_products(self, category_filter: Optional[ProductType] = None, active_only: bool = True) -> List[Product]:
        """Obtiene todos los productos activos, con filtro opcional de categoría."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        query = "SELECT * FROM products WHERE 1=1"
        params: list = []

        if active_only:
            query += " AND is_active = 1"
        if category_filter:
            query += " AND category = ?"
            params.append(category_filter.value)

        query += " ORDER BY brand, name ASC"
        cursor.execute(query, params)
        rows = cursor.fetchall()

        products = []
        for row in rows:
            product = self._map_row_to_product(row)
            if product.category == ProductType.FOOTWEAR:
                product.sizes = self._get_footwear_sizes(cursor, product.id)
            products.append(product)

        conn.close()
        return products

    def get_product_by_id(self, product_id: int) -> Optional[Product]:
        """Obtiene un producto por su ID."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return None

        product = self._map_row_to_product(row)
        if product.category == ProductType.FOOTWEAR:
            product.sizes = self._get_footwear_sizes(cursor, product.id)
        conn.close()
        return product

    def get_product_by_sku(self, sku: str) -> Optional[Product]:
        """Obtiene un producto por su código SKU único."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products WHERE UPPER(sku) = UPPER(?)", (sku.strip(),))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return None

        product = self._map_row_to_product(row)
        if product.category == ProductType.FOOTWEAR:
            product.sizes = self._get_footwear_sizes(cursor, product.id)
        conn.close()
        return product

    def add_product(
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
        """Registra un nuevo producto (y sus tallas si es calzado) dentro de una transacción."""
        family = (olfactory_family or "N/A").strip() or "N/A"
        conn = get_connection(self.db_path)
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                """INSERT INTO products (sku, name, brand, category, olfactory_family, unit_price, stock_units, stock_ml, bottle_capacity_ml)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (sku.strip().upper(), name.strip(), brand.strip(), category.value, family, unit_price, stock_units, stock_ml, bottle_capacity_ml),
            )
            product_id = cursor.lastrowid

            if category == ProductType.FOOTWEAR and sizes:
                for size, stock in sizes:
                    cursor.execute(
                        "INSERT INTO footwear_sizes (product_id, size, stock) VALUES (?, ?, ?)",
                        (product_id, size.strip(), int(stock)),
                    )
        conn.close()
        return product_id

    def update_product_price(self, product_id: int, new_price: float) -> bool:
        """Actualiza el precio unitario de un producto existente sin alterar ventas históricas."""
        rounded_price = round(float(new_price), 2)
        if rounded_price <= 0:
            raise ValueError("El precio unitario debe ser mayor a cero.")
        conn = get_connection(self.db_path)
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE products SET unit_price = ? WHERE id = ?",
                (rounded_price, product_id),
            )
            updated = cursor.rowcount > 0
        conn.close()
        return updated

    def restock_sealed_product(self, product_id: int, quantity: int) -> bool:
        """Incrementa unidades en stock para perfumes sellados."""
        if quantity <= 0:
            raise ValueError("La cantidad a reabastecer debe ser positiva.")
        conn = get_connection(self.db_path)
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE products SET stock_units = stock_units + ? WHERE id = ? AND category = 'FRAGRANCE_SEALED'",
                (quantity, product_id),
            )
            updated = cursor.rowcount > 0
        conn.close()
        return updated

    def restock_decant_ml(self, product_id: int, added_ml: float) -> bool:
        """Incrementa los mililitros disponibles en la botella madre de decant."""
        if added_ml <= 0:
            raise ValueError("Los mililitros a agregar deben ser positivos.")
        conn = get_connection(self.db_path)
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE products SET stock_ml = stock_ml + ? WHERE id = ? AND category = 'FRAGRANCE_DECANT'",
                (added_ml, product_id),
            )
            updated = cursor.rowcount > 0
        conn.close()
        return updated

    def restock_footwear_size(self, product_id: int, size: str, quantity: int) -> bool:
        """Incrementa el stock para una talla específica o la crea si no existe."""
        if quantity <= 0:
            raise ValueError("La cantidad de pares debe ser positiva.")
        conn = get_connection(self.db_path)
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                """INSERT INTO footwear_sizes (product_id, size, stock)
                   VALUES (?, ?, ?)
                   ON CONFLICT(product_id, size) DO UPDATE SET stock = stock + excluded.stock""",
                (product_id, size.strip(), quantity),
            )
            updated = cursor.rowcount > 0
        conn.close()
        return updated

    def get_discount_rules(self, active_only: bool = True) -> List[DiscountRule]:
        """Carga las reglas de descuento activas."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()
        query = "SELECT * FROM discount_rules"
        if active_only:
            query += " WHERE is_active = 1"
        cursor.execute(query)
        rows = cursor.fetchall()
        rules = [
            DiscountRule(
                id=row["id"],
                name=row["name"],
                rule_type=DiscountType(row["rule_type"]),
                category_target=row["category_target"],
                min_quantity=row["min_quantity"],
                discount_pct=row["discount_pct"],
                discount_amount=row["discount_amount"],
                promo_code=row["promo_code"],
                is_active=bool(row["is_active"]),
            )
            for row in rows
        ]
        conn.close()
        return rules

    def get_discount_by_promo(self, promo_code: str) -> Optional[DiscountRule]:
        """Busca un código promocional activo."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM discount_rules WHERE UPPER(promo_code) = UPPER(?) AND is_active = 1",
            (promo_code.strip(),),
        )
        row = cursor.fetchone()
        conn.close()
        if not row:
            return None
        return DiscountRule(
            id=row["id"],
            name=row["name"],
            rule_type=DiscountType(row["rule_type"]),
            category_target=row["category_target"],
            min_quantity=row["min_quantity"],
            discount_pct=row["discount_pct"],
            discount_amount=row["discount_amount"],
            promo_code=row["promo_code"],
            is_active=bool(row["is_active"]),
        )

    def _get_footwear_sizes(self, cursor: sqlite3.Cursor, product_id: int) -> List[FootwearSize]:
        cursor.execute(
            "SELECT * FROM footwear_sizes WHERE product_id = ? ORDER BY CAST(REPLACE(REPLACE(size, 'US ', ''), 'MX ', '') AS REAL)",
            (product_id,),
        )
        rows = cursor.fetchall()
        return [
            FootwearSize(
                id=row["id"],
                product_id=row["product_id"],
                size=row["size"],
                stock=row["stock"],
            )
            for row in rows
        ]

    def _map_row_to_product(self, row: sqlite3.Row) -> Product:
        keys = row.keys()
        olfactory = row["olfactory_family"] if "olfactory_family" in keys and row["olfactory_family"] else "N/A"
        return Product(
            id=row["id"],
            sku=row["sku"],
            name=row["name"],
            brand=row["brand"],
            category=ProductType(row["category"]),
            olfactory_family=olfactory,
            unit_price=float(row["unit_price"]),
            stock_units=int(row["stock_units"]),
            stock_ml=float(row["stock_ml"]),
            bottle_capacity_ml=float(row["bottle_capacity_ml"]) if row["bottle_capacity_ml"] is not None else None,
            is_active=bool(row["is_active"]),
        )
