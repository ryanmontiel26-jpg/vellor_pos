"""Inicialización de la base de datos SQLite y carga de catálogo inicial."""

import sqlite3
from pathlib import Path
from typing import Optional, Union
from config import DATABASE_PATH
from database.connection import get_connection


def init_database(db_path: Optional[Union[str, Path]] = None, seed_sample_data: bool = True) -> None:
    """Inicializa el esquema de base de datos y carga datos de ejemplo si está vacía."""
    conn = get_connection(db_path)
    schema_file = Path(__file__).resolve().parent / "schema.sql"

    with open(schema_file, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    with conn:
        conn.executescript(schema_sql)
        _migrate_sales_table_if_needed(conn)

    if seed_sample_data:
        seed_data(conn)

    conn.close()


def _migrate_sales_table_if_needed(conn: sqlite3.Connection) -> None:
    """Migra la tabla sales si proviene de una versión anterior sin soporte a meses,
    y repara cualquier referencia rota hacia sales_legacy en sale_items."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(sales)")
    columns = {row["name"] for row in cursor.fetchall()}

    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='sales'")
    ddl_row = cursor.fetchone()
    ddl = ddl_row["sql"] if ddl_row and ddl_row["sql"] else ""

    needs_migration = (
        "surcharge_total" not in columns
        or "installment_months" not in columns
        or "monthly_payment" not in columns
        or "'INSTALLMENTS'" not in ddl
    )

    if needs_migration:
        cursor.execute("PRAGMA foreign_keys = OFF;")
        cursor.execute("PRAGMA legacy_alter_table = ON;")
        cursor.execute("ALTER TABLE sales RENAME TO sales_legacy;")
        cursor.execute(
            """CREATE TABLE sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt_number TEXT UNIQUE NOT NULL,
                subtotal REAL NOT NULL CHECK (subtotal >= 0),
                discount_total REAL NOT NULL DEFAULT 0.0 CHECK (discount_total >= 0),
                surcharge_total REAL NOT NULL DEFAULT 0.0 CHECK (surcharge_total >= 0),
                final_total REAL NOT NULL CHECK (final_total >= 0),
                payment_method TEXT NOT NULL CHECK (payment_method IN ('CASH', 'CARD', 'TRANSFER', 'INSTALLMENTS')),
                installment_months INTEGER DEFAULT NULL CHECK (installment_months IS NULL OR (installment_months >= 1 AND installment_months <= 3)),
                monthly_payment REAL DEFAULT NULL CHECK (monthly_payment IS NULL OR monthly_payment >= 0),
                promo_code TEXT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );"""
        )
        cursor.execute(
            """INSERT INTO sales (id, receipt_number, subtotal, discount_total, surcharge_total, final_total,
                                  payment_method, installment_months, monthly_payment, promo_code, notes, created_at)
               SELECT id, receipt_number, subtotal, discount_total, 0.0, final_total,
                      payment_method, NULL, NULL, promo_code, notes, created_at
               FROM sales_legacy;"""
        )
        cursor.execute("DROP TABLE sales_legacy;")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sales_created_at ON sales(created_at);")
        cursor.execute("PRAGMA legacy_alter_table = OFF;")
        cursor.execute("PRAGMA foreign_keys = ON;")

    _repair_sale_items_fk_if_needed(conn)


def _repair_sale_items_fk_if_needed(conn: sqlite3.Connection) -> None:
    """Repara sale_items si su FOREIGN KEY quedó apuntando a sales_legacy tras un RENAME."""
    cursor = conn.cursor()
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='sale_items'")
    row = cursor.fetchone()
    if not row or not row["sql"]:
        return

    if "sales_legacy" not in row["sql"]:
        return

    cursor.execute("PRAGMA foreign_keys = OFF;")
    cursor.execute("PRAGMA legacy_alter_table = ON;")
    cursor.execute("ALTER TABLE sale_items RENAME TO sale_items_repair;")
    cursor.execute(
        """CREATE TABLE sale_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            product_name TEXT NOT NULL,
            variant_info TEXT NOT NULL,
            quantity REAL NOT NULL CHECK (quantity > 0),
            unit_price REAL NOT NULL CHECK (unit_price >= 0),
            line_subtotal REAL NOT NULL CHECK (line_subtotal >= 0),
            line_discount REAL NOT NULL DEFAULT 0.0 CHECK (line_discount >= 0),
            line_total REAL NOT NULL CHECK (line_total >= 0),
            FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id)
        );"""
    )
    cursor.execute(
        """INSERT INTO sale_items (id, sale_id, product_id, category, product_name, variant_info,
                                   quantity, unit_price, line_subtotal, line_discount, line_total)
           SELECT id, sale_id, product_id, category, product_name, variant_info,
                  quantity, unit_price, line_subtotal, line_discount, line_total
           FROM sale_items_repair;"""
    )
    cursor.execute("DROP TABLE sale_items_repair;")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_sale_items_sale ON sale_items(sale_id);")
    cursor.execute("PRAGMA legacy_alter_table = OFF;")
    cursor.execute("PRAGMA foreign_keys = ON;")


def seed_data(conn: sqlite3.Connection) -> None:
    """Carga el inventario inicial de perfumería sellada, decants y calzado."""
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM products")
    if cursor.fetchone()[0] > 0:
        return  # Ya existen productos registrados

    # 1. Botellas de Perfume Selladas
    sealed_perfumes = [
        ("FRAG-SELL-01", "Aventus (100ml EDP)", "Creed", "FRAGRANCE_SEALED", 340.00, 4, 0.0, 100.0),
        ("FRAG-SELL-02", "Baccarat Rouge 540 (70ml Extrait)", "Maison Francis Kurkdjian", "FRAGRANCE_SEALED", 410.00, 3, 0.0, 70.0),
        ("FRAG-SELL-03", "Tobacco Vanille (50ml EDP)", "Tom Ford", "FRAGRANCE_SEALED", 295.00, 2, 0.0, 50.0),
        ("FRAG-SELL-04", "Bleu de Chanel (100ml Parfum)", "Chanel", "FRAGRANCE_SEALED", 185.00, 1, 0.0, 100.0),
        ("FRAG-SELL-05", "Grand Soir (70ml EDP)", "Maison Francis Kurkdjian", "FRAGRANCE_SEALED", 245.00, 5, 0.0, 70.0),
    ]
    cursor.executemany(
        """INSERT INTO products (sku, name, brand, category, unit_price, stock_units, stock_ml, bottle_capacity_ml)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        sealed_perfumes,
    )

    # 2. Decants de Fragancias (Control por mililitros disponibles)
    decant_perfumes = [
        ("DEC-ROUGE-540", "Baccarat Rouge 540 Decant", "Maison Francis Kurkdjian", "FRAGRANCE_DECANT", 5.50, 0, 65.0, 100.0),
        ("DEC-AVENTUS", "Aventus Decant (Botella Madre)", "Creed", "FRAGRANCE_DECANT", 4.20, 0, 80.0, 100.0),
        ("DEC-SANTAL-33", "Santal 33 Decant", "Le Labo", "FRAGRANCE_DECANT", 3.80, 0, 45.0, 100.0),
        ("DEC-ANGEL-SH", "Angels' Share Decant", "By Kilian", "FRAGRANCE_DECANT", 4.80, 0, 12.0, 50.0),
        ("DEC-LAYTON", "Layton Decant", "Parfums de Marly", "FRAGRANCE_DECANT", 3.50, 0, 75.0, 125.0),
    ]
    cursor.executemany(
        """INSERT INTO products (sku, name, brand, category, unit_price, stock_units, stock_ml, bottle_capacity_ml)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        decant_perfumes,
    )

    # 3. Calzado / Sneakers
    footwear_products = [
        ("CALZ-DUNK-PANDA", "Dunk Low 'Panda'", "Nike", "FOOTWEAR", 125.00, 0, 0.0, None),
        ("CALZ-AJ1-LOST", "Air Jordan 1 High OG 'Lost & Found'", "Jordan", "FOOTWEAR", 260.00, 0, 0.0, None),
        ("CALZ-NB-9060", "9060 'Rain Cloud'", "New Balance", "FOOTWEAR", 155.00, 0, 0.0, None),
        ("CALZ-YEEZY-350", "Yeezy Boost 350 V2 'Onyx'", "Adidas", "FOOTWEAR", 230.00, 0, 0.0, None),
    ]
    cursor.executemany(
        """INSERT INTO products (sku, name, brand, category, unit_price, stock_units, stock_ml, bottle_capacity_ml)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        footwear_products,
    )

    cursor.execute("SELECT id, sku FROM products WHERE category = 'FOOTWEAR'")
    shoes_by_sku = {row["sku"]: row["id"] for row in cursor.fetchall()}

    footwear_sizes = [
        # Dunk Panda
        (shoes_by_sku["CALZ-DUNK-PANDA"], "US 8.5", 2),
        (shoes_by_sku["CALZ-DUNK-PANDA"], "US 9.0", 3),
        (shoes_by_sku["CALZ-DUNK-PANDA"], "US 9.5", 1),
        (shoes_by_sku["CALZ-DUNK-PANDA"], "US 10.0", 4),
        (shoes_by_sku["CALZ-DUNK-PANDA"], "US 10.5", 2),
        # AJ1 Lost & Found
        (shoes_by_sku["CALZ-AJ1-LOST"], "US 9.0", 1),
        (shoes_by_sku["CALZ-AJ1-LOST"], "US 9.5", 2),
        (shoes_by_sku["CALZ-AJ1-LOST"], "US 10.0", 2),
        (shoes_by_sku["CALZ-AJ1-LOST"], "US 10.5", 1),
        # New Balance 9060
        (shoes_by_sku["CALZ-NB-9060"], "US 8.5", 1),
        (shoes_by_sku["CALZ-NB-9060"], "US 9.0", 2),
        (shoes_by_sku["CALZ-NB-9060"], "US 9.5", 3),
        (shoes_by_sku["CALZ-NB-9060"], "US 10.0", 1),
        # Yeezy 350
        (shoes_by_sku["CALZ-YEEZY-350"], "US 9.5", 1),
        (shoes_by_sku["CALZ-YEEZY-350"], "US 10.0", 1),
    ]
    cursor.executemany(
        """INSERT INTO footwear_sizes (product_id, size, stock)
           VALUES (?, ?, ?)""",
        footwear_sizes,
    )

    # 4. Reglas de Descuento por Volumen, Pares y Códigos Promocionales
    discount_rules = [
        ("Decant Nivel 1 (10ml+ 10% Desc.)", "VOLUME_ML", "FRAGRANCE_DECANT", 10.0, 10.0, 0.0, None),
        ("Decant Nivel 2 (20ml+ 15% Desc.)", "VOLUME_ML", "FRAGRANCE_DECANT", 20.0, 15.0, 0.0, None),
        ("Multi-Par Calzado (2+ Pares 5% Desc.)", "BULK_UNITS", "FOOTWEAR", 2.0, 5.0, 0.0, None),
        ("Código VIP (10% Desc. en Orden)", "ORDER_PROMO", None, 1.0, 10.0, 0.0, "VELLOR10"),
        ("Cupón Bienvenida ($20 Fijo)", "ORDER_PROMO", None, 1.0, 0.0, 20.0, "WELCOME20"),
    ]
    cursor.executemany(
        """INSERT INTO discount_rules (name, rule_type, category_target, min_quantity, discount_pct, discount_amount, promo_code)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        discount_rules,
    )

    conn.commit()


if __name__ == "__main__":
    init_database()
    print("Base de datos inicializada correctamente en:", DATABASE_PATH)
