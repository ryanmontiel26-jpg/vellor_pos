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

    try:
        conn.executescript(schema_sql)
        _migrate_products_table_if_needed(conn)
        _migrate_sales_table_if_needed(conn)
        _repair_sale_items_fk_if_needed(conn)
        _repair_credit_accounts_fk_if_needed(conn)
        _repair_credit_movements_fk_if_needed(conn)
        _backfill_credit_accounts_if_needed(conn)
        conn.commit()

        if seed_sample_data:
            seed_data(conn)
    finally:
        conn.close()


_DEFAULT_OLFACTORY_BY_SKU = {
    "FRAG-SELL-01": "Amaderada",
    "FRAG-SELL-02": "Ámbar / Oriental",
    "FRAG-SELL-03": "Ámbar / Oriental",
    "FRAG-SELL-04": "Aromática",
    "FRAG-SELL-05": "Ámbar / Oriental",
    "DEC-ROUGE-540": "Ámbar / Oriental",
    "DEC-AVENTUS": "Amaderada",
    "DEC-SANTAL-33": "Amaderada",
    "DEC-ANGEL-SH": "Gourmand",
    "DEC-LAYTON": "Especiada",
}


def _migrate_products_table_if_needed(conn: sqlite3.Connection) -> None:
    """Agrega la columna olfactory_family si falta y rellena los productos existentes."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(products)")
    columns = {row["name"] for row in cursor.fetchall()}

    if "olfactory_family" not in columns:
        cursor.execute("ALTER TABLE products ADD COLUMN olfactory_family TEXT NOT NULL DEFAULT 'N/A';")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_products_olfactory ON products(olfactory_family);")

    # Backfill seguro para fragancias existentes sin familia asignada
    for sku, family in _DEFAULT_OLFACTORY_BY_SKU.items():
        cursor.execute(
            """UPDATE products
               SET olfactory_family = ?
               WHERE UPPER(sku) = UPPER(?) AND (olfactory_family IS NULL OR olfactory_family = '' OR olfactory_family = 'N/A')""",
            (family, sku),
        )


def _backfill_credit_accounts_if_needed(conn: sqlite3.Connection) -> None:
    """Crea cuentas a crédito para ventas previas a meses que aún no tengan registro."""
    cursor = conn.cursor()
    cursor.execute(
        """SELECT s.id, s.receipt_number, s.final_total, s.installment_months, s.monthly_payment, s.notes, s.created_at
           FROM sales s
           LEFT JOIN credit_accounts ca ON ca.sale_id = s.id
           WHERE s.payment_method = 'INSTALLMENTS' AND ca.id IS NULL"""
    )
    missing = cursor.fetchall()
    for row in missing:
        months = row["installment_months"] or 1
        final_total = float(row["final_total"])
        monthly = float(row["monthly_payment"]) if row["monthly_payment"] is not None else round(final_total / months, 2)
        customer = (row["notes"] or "").strip() or "Cliente General"
        created_at = row["created_at"]
        cursor.execute(
            """INSERT INTO credit_accounts (
                   sale_id, receipt_number, customer_name, original_total, remaining_balance,
                   installment_months, monthly_payment, status, created_at, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?)""",
            (row["id"], row["receipt_number"], customer, final_total, final_total, months, monthly, created_at, created_at),
        )
        acc_id = cursor.lastrowid
        cursor.execute(
            """INSERT INTO credit_movements (
                   credit_account_id, action_type, amount_delta, previous_balance, new_balance, note, created_at
               ) VALUES (?, 'OPENING', ?, 0.0, ?, ?, ?)""",
            (acc_id, final_total, final_total, f"Apertura plan {months} meses (migrado)", created_at),
        )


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
        conn.commit()
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute("PRAGMA legacy_alter_table = ON;")
        cursor = conn.cursor()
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
        conn.commit()
        conn.execute("PRAGMA legacy_alter_table = OFF;")
        conn.execute("PRAGMA foreign_keys = ON;")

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

    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.execute("PRAGMA legacy_alter_table = ON;")
    cursor = conn.cursor()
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
    conn.commit()
    conn.execute("PRAGMA legacy_alter_table = OFF;")
    conn.execute("PRAGMA foreign_keys = ON;")


def _repair_credit_accounts_fk_if_needed(conn: sqlite3.Connection) -> None:
    """Repara credit_accounts si su FOREIGN KEY quedó apuntando a sales_legacy tras un RENAME."""
    cursor = conn.cursor()
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='credit_accounts'")
    row = cursor.fetchone()
    if not row or not row["sql"] or "sales_legacy" not in row["sql"]:
        return

    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.execute("PRAGMA legacy_alter_table = ON;")
    cursor = conn.cursor()
    cursor.execute("ALTER TABLE credit_accounts RENAME TO credit_accounts_repair;")
    cursor.execute(
        """CREATE TABLE credit_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_id INTEGER UNIQUE NOT NULL,
            receipt_number TEXT NOT NULL,
            customer_name TEXT NOT NULL DEFAULT 'Cliente General',
            original_total REAL NOT NULL CHECK (original_total >= 0),
            remaining_balance REAL NOT NULL CHECK (remaining_balance >= 0),
            installment_months INTEGER NOT NULL CHECK (installment_months >= 1 AND installment_months <= 3),
            monthly_payment REAL NOT NULL CHECK (monthly_payment >= 0),
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'SETTLED')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE
        );"""
    )
    cursor.execute(
        """INSERT INTO credit_accounts (id, sale_id, receipt_number, customer_name, original_total,
                                         remaining_balance, installment_months, monthly_payment,
                                         status, created_at, updated_at)
           SELECT id, sale_id, receipt_number, customer_name, original_total,
                  remaining_balance, installment_months, monthly_payment,
                  status, created_at, updated_at
           FROM credit_accounts_repair;"""
    )
    cursor.execute("DROP TABLE credit_accounts_repair;")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_credit_status ON credit_accounts(status);")
    conn.commit()
    conn.execute("PRAGMA legacy_alter_table = OFF;")
    conn.execute("PRAGMA foreign_keys = ON;")


def _repair_credit_movements_fk_if_needed(conn: sqlite3.Connection) -> None:
    """Repara credit_movements si su FOREIGN KEY quedó apuntando a credit_accounts_repair."""
    cursor = conn.cursor()
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='credit_movements'")
    row = cursor.fetchone()
    if not row or not row["sql"] or "credit_accounts_repair" not in row["sql"]:
        return

    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.execute("PRAGMA legacy_alter_table = ON;")
    cursor = conn.cursor()
    cursor.execute("ALTER TABLE credit_movements RENAME TO credit_movements_repair;")
    cursor.execute(
        """CREATE TABLE credit_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            credit_account_id INTEGER NOT NULL,
            action_type TEXT NOT NULL CHECK (action_type IN ('OPENING', 'PAYMENT', 'SURCHARGE', 'DISCOUNT', 'ADJUSTMENT', 'STATUS_CHANGE')),
            amount_delta REAL NOT NULL,
            previous_balance REAL NOT NULL CHECK (previous_balance >= 0),
            new_balance REAL NOT NULL CHECK (new_balance >= 0),
            note TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (credit_account_id) REFERENCES credit_accounts(id) ON DELETE CASCADE
        );"""
    )
    cursor.execute(
        """INSERT INTO credit_movements (id, credit_account_id, action_type, amount_delta,
                                         previous_balance, new_balance, note, created_at)
           SELECT id, credit_account_id, action_type, amount_delta,
                  previous_balance, new_balance, note, created_at
           FROM credit_movements_repair;"""
    )
    cursor.execute("DROP TABLE credit_movements_repair;")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_credit_movements_account ON credit_movements(credit_account_id);")
    conn.commit()
    conn.execute("PRAGMA legacy_alter_table = OFF;")
    conn.execute("PRAGMA foreign_keys = ON;")


def seed_data(conn: sqlite3.Connection) -> None:
    """Carga el inventario inicial de perfumería sellada, decants y calzado."""
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM products")
    if cursor.fetchone()[0] > 0:
        return  # Ya existen productos registrados

    # 1. Botellas de Perfume Selladas
    sealed_perfumes = [
        ("FRAG-SELL-01", "Aventus (100ml EDP)", "Creed", "FRAGRANCE_SEALED", "Amaderada", 340.00, 4, 0.0, 100.0),
        ("FRAG-SELL-02", "Baccarat Rouge 540 (70ml Extrait)", "Maison Francis Kurkdjian", "FRAGRANCE_SEALED", "Ámbar / Oriental", 410.00, 3, 0.0, 70.0),
        ("FRAG-SELL-03", "Tobacco Vanille (50ml EDP)", "Tom Ford", "FRAGRANCE_SEALED", "Ámbar / Oriental", 295.00, 2, 0.0, 50.0),
        ("FRAG-SELL-04", "Bleu de Chanel (100ml Parfum)", "Chanel", "FRAGRANCE_SEALED", "Aromática", 185.00, 1, 0.0, 100.0),
        ("FRAG-SELL-05", "Grand Soir (70ml EDP)", "Maison Francis Kurkdjian", "FRAGRANCE_SEALED", "Ámbar / Oriental", 245.00, 5, 0.0, 70.0),
    ]
    cursor.executemany(
        """INSERT INTO products (sku, name, brand, category, olfactory_family, unit_price, stock_units, stock_ml, bottle_capacity_ml)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        sealed_perfumes,
    )

    # 2. Decants de Fragancias (Control por mililitros disponibles)
    decant_perfumes = [
        ("DEC-ROUGE-540", "Baccarat Rouge 540 Decant", "Maison Francis Kurkdjian", "FRAGRANCE_DECANT", "Ámbar / Oriental", 5.50, 0, 65.0, 100.0),
        ("DEC-AVENTUS", "Aventus Decant (Botella Madre)", "Creed", "FRAGRANCE_DECANT", "Amaderada", 4.20, 0, 80.0, 100.0),
        ("DEC-SANTAL-33", "Santal 33 Decant", "Le Labo", "FRAGRANCE_DECANT", "Amaderada", 3.80, 0, 45.0, 100.0),
        ("DEC-ANGEL-SH", "Angels' Share Decant", "By Kilian", "FRAGRANCE_DECANT", "Gourmand", 4.80, 0, 12.0, 50.0),
        ("DEC-LAYTON", "Layton Decant", "Parfums de Marly", "FRAGRANCE_DECANT", "Especiada", 3.50, 0, 75.0, 125.0),
    ]
    cursor.executemany(
        """INSERT INTO products (sku, name, brand, category, olfactory_family, unit_price, stock_units, stock_ml, bottle_capacity_ml)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        decant_perfumes,
    )

    # 3. Calzado / Sneakers
    footwear_products = [
        ("CALZ-DUNK-PANDA", "Dunk Low 'Panda'", "Nike", "FOOTWEAR", "N/A", 125.00, 0, 0.0, None),
        ("CALZ-AJ1-LOST", "Air Jordan 1 High OG 'Lost & Found'", "Jordan", "FOOTWEAR", "N/A", 260.00, 0, 0.0, None),
        ("CALZ-NB-9060", "9060 'Rain Cloud'", "New Balance", "FOOTWEAR", "N/A", 155.00, 0, 0.0, None),
        ("CALZ-YEEZY-350", "Yeezy Boost 350 V2 'Onyx'", "Adidas", "FOOTWEAR", "N/A", 230.00, 0, 0.0, None),
    ]
    cursor.executemany(
        """INSERT INTO products (sku, name, brand, category, olfactory_family, unit_price, stock_units, stock_ml, bottle_capacity_ml)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
