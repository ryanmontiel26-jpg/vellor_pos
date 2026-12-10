-- ====================================================================
-- Vellor POS - SQLite Database Schema
-- Supports:
-- 1. Sealed Fragrance Bottles (tracked by unit stock)
-- 2. Fragrance Decants (tracked by available remaining milliliters)
-- 3. Footwear / Sneakers (tracked by size / pair stock)
-- 4. Tiered volume discounts and sales transactions
-- ====================================================================

PRAGMA foreign_keys = ON;

-- 1. Products Table
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    brand TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('FRAGRANCE_SEALED', 'FRAGRANCE_DECANT', 'FOOTWEAR')),
    olfactory_family TEXT NOT NULL DEFAULT 'N/A',
    unit_price REAL NOT NULL CHECK (unit_price >= 0),
    stock_units INTEGER DEFAULT 0 CHECK (stock_units >= 0),
    stock_ml REAL DEFAULT 0.0 CHECK (stock_ml >= 0.0),
    bottle_capacity_ml REAL DEFAULT NULL,
    is_active INTEGER DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Footwear Size Variants Table
CREATE TABLE IF NOT EXISTS footwear_sizes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    size TEXT NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
    UNIQUE(product_id, size)
);

-- 3. Discount Rules Table (Tier/Volume & Promo rules)
CREATE TABLE IF NOT EXISTS discount_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    rule_type TEXT NOT NULL CHECK (rule_type IN ('VOLUME_ML', 'BULK_UNITS', 'ORDER_PROMO')),
    category_target TEXT CHECK (category_target IN ('FRAGRANCE_SEALED', 'FRAGRANCE_DECANT', 'FOOTWEAR', NULL)),
    min_quantity REAL DEFAULT 1.0,
    discount_pct REAL DEFAULT 0.0 CHECK (discount_pct >= 0 AND discount_pct <= 100),
    discount_amount REAL DEFAULT 0.0 CHECK (discount_amount >= 0),
    promo_code TEXT UNIQUE,
    is_active INTEGER DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- 4. Sales Header Table
CREATE TABLE IF NOT EXISTS sales (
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
);

-- 5. Sale Line Items Table
CREATE TABLE IF NOT EXISTS sale_items (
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
);

-- 6. Credit / Installment Accounts Table
CREATE TABLE IF NOT EXISTS credit_accounts (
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
);

-- 7. Credit Account Movement History Table (Audit Log)
CREATE TABLE IF NOT EXISTS credit_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    credit_account_id INTEGER NOT NULL,
    action_type TEXT NOT NULL CHECK (action_type IN ('OPENING', 'PAYMENT', 'SURCHARGE', 'DISCOUNT', 'ADJUSTMENT', 'STATUS_CHANGE')),
    amount_delta REAL NOT NULL,
    previous_balance REAL NOT NULL CHECK (previous_balance >= 0),
    new_balance REAL NOT NULL CHECK (new_balance >= 0),
    note TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (credit_account_id) REFERENCES credit_accounts(id) ON DELETE CASCADE
);

-- Indexes for fast lookups
CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
CREATE INDEX IF NOT EXISTS idx_footwear_product_size ON footwear_sizes(product_id, size);
CREATE INDEX IF NOT EXISTS idx_sales_created_at ON sales(created_at);
CREATE INDEX IF NOT EXISTS idx_sale_items_sale ON sale_items(sale_id);
CREATE INDEX IF NOT EXISTS idx_credit_status ON credit_accounts(status);
CREATE INDEX IF NOT EXISTS idx_credit_movements_account ON credit_movements(credit_account_id);
