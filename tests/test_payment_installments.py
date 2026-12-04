"""Pruebas unitarias para métodos de pago, compras a meses (máx. 3), recargo +15% y mínimo > $500 MXN."""

import sys
import tempfile
import uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
import sqlite3
import config
from database.db_init import init_database
from models.product import Product, ProductType
from models.sale import CartItem, PaymentMethod
from repositories.product_repository import ProductRepository
from repositories.sales_repository import SalesRepository
from services.inventory_service import InventoryService
from services.pos_service import POSService
from services.pricing_service import PricingService


class TestPaymentInstallments(unittest.TestCase):
    def setUp(self):
        self.shared_uri = f"file:mem_test_pay_{uuid.uuid4().hex}?mode=memory&cache=shared"
        self.anchor_conn = sqlite3.connect(self.shared_uri, uri=True)
        self.anchor_conn.execute("PRAGMA foreign_keys = ON;")

        self.temp_dir = tempfile.TemporaryDirectory()
        self.orig_receipts_dir = config.RECEIPTS_DIR
        config.RECEIPTS_DIR = Path(self.temp_dir.name)

        init_database(self.shared_uri, seed_sample_data=True)
        self.product_repo = ProductRepository(self.shared_uri)
        self.sales_repo = SalesRepository(self.shared_uri)
        self.pricing_service = PricingService(self.product_repo.get_discount_rules())
        self.inventory_service = InventoryService(self.product_repo)
        self.pos_service = POSService(
            self.product_repo, self.sales_repo, self.pricing_service, self.inventory_service
        )

    def tearDown(self):
        config.RECEIPTS_DIR = self.orig_receipts_dir
        self.temp_dir.cleanup()
        self.anchor_conn.close()

    def test_cash_and_card_no_surcharge(self):
        """Efectivo y Tarjeta no deben aplicar recargo del 15%."""
        p_aventus = self.product_repo.get_product_by_sku("FRAG-SELL-01")  # $340 * 2 = $680 (> $500)
        self.pos_service.add_to_cart(p_aventus, quantity=2)

        sale_cash = self.pos_service.checkout(PaymentMethod.CASH)
        self.assertEqual(sale_cash.surcharge_total, 0.0)
        self.assertEqual(sale_cash.final_total, 680.00)
        self.assertIsNone(sale_cash.installment_months)

        self.pos_service.add_to_cart(p_aventus, quantity=2)
        sale_card = self.pos_service.checkout(PaymentMethod.CARD)
        self.assertEqual(sale_card.surcharge_total, 0.0)
        self.assertEqual(sale_card.final_total, 680.00)

    def test_installments_blocked_under_or_equal_500_mxn(self):
        """No permite pago a meses si el total es menor o igual a $500.00 MXN (incluyendo $500 exactos)."""
        # Caso 1: $340.00 (< $500)
        p_aventus = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        self.pos_service.add_to_cart(p_aventus, quantity=1)
        self.assertFalse(self.pos_service.is_installments_eligible())
        with self.assertRaises(ValueError):
            self.pos_service.checkout(PaymentMethod.INSTALLMENTS, installment_months=3)

        # Caso 2: exactamente $500.00 MXN (regla pide estrictamente mayor a 500)
        exact_500_prod = Product(
            id=999,
            sku="TEST-500",
            name="Producto Exacto 500",
            brand="Vellor",
            category=ProductType.FRAGRANCE_SEALED,
            unit_price=500.00,
            stock_units=2,
        )
        cart = [CartItem(product=exact_500_prod, variant_info="Botella Sellada", quantity=1, unit_price=500.00)]
        self.assertFalse(self.pricing_service.is_installments_eligible(500.00))
        with self.assertRaises(ValueError):
            self.pricing_service.calculate_payment_breakdown(
                cart, payment_method=PaymentMethod.INSTALLMENTS, installment_months=2, strict=True
            )

    def test_installments_invalid_months_rejected(self):
        """Solo se permiten 1, 2 o 3 meses; 0 o 4+ deben fallar."""
        p_br540 = self.product_repo.get_product_by_sku("FRAG-SELL-02")  # $410 * 2 = $820 (> $500)
        self.pos_service.add_to_cart(p_br540, quantity=2)
        self.assertTrue(self.pos_service.is_installments_eligible())

        for bad_months in (0, -1, 4, 6, None):
            with self.assertRaises(ValueError):
                self.pos_service.checkout(PaymentMethod.INSTALLMENTS, installment_months=bad_months)

    def test_installments_15_percent_surcharge_and_persistence(self):
        """Verifica recargo automático del 15%, mensualidad, persistencia en SQLite y ticket."""
        # 2x Aventus = $680.00 MXN (> $500 MXN)
        p_aventus = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        self.pos_service.add_to_cart(p_aventus, quantity=2)

        # Recargo esperado: 680 * 0.15 = 102.00; Total = 782.00; 3 meses = 260.67
        sale = self.pos_service.checkout(PaymentMethod.INSTALLMENTS, installment_months=3, notes="Plan 3M")
        self.assertEqual(sale.subtotal, 680.00)
        self.assertEqual(sale.surcharge_total, 102.00)
        self.assertEqual(sale.final_total, 782.00)
        self.assertEqual(sale.installment_months, 3)
        self.assertEqual(sale.monthly_payment, 260.67)

        # Verificar persistencia en SQLite
        loaded = self.sales_repo.get_sale_by_receipt(sale.receipt_number)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.payment_method, PaymentMethod.INSTALLMENTS)
        self.assertEqual(loaded.surcharge_total, 102.00)
        self.assertEqual(loaded.final_total, 782.00)
        self.assertEqual(loaded.installment_months, 3)
        self.assertEqual(loaded.monthly_payment, 260.67)

        # Verificar ticket generado
        receipt_text = self.pos_service.format_receipt_text(loaded)
        self.assertIn("A meses (3 meses)", receipt_text)
        self.assertIn("+15%", receipt_text)
        self.assertIn("102.00", receipt_text)
        self.assertIn("782.00", receipt_text)
        self.assertIn("260.67", receipt_text)

    def test_promo_discount_drops_order_below_500_blocks_installments(self):
        """Si un cupón baja el total a <= $500 MXN, el pago a meses debe bloquearse."""
        # 1x Grand Soir ($245) + 1x AJ1 ($260) = $505.00 MXN (> $500)
        p_soir = self.product_repo.get_product_by_sku("FRAG-SELL-05")
        p_aj1 = self.product_repo.get_product_by_sku("CALZ-AJ1-LOST")
        self.pos_service.add_to_cart(p_soir, quantity=1)
        self.pos_service.add_to_cart(p_aj1, quantity=1, selected_size="US 9.5")
        self.assertTrue(self.pos_service.is_installments_eligible())

        # Aplicar WELCOME20 (-$20) -> base = $485.00 <= $500
        self.pos_service.apply_promo_code("WELCOME20")
        self.assertFalse(self.pos_service.is_installments_eligible())
        with self.assertRaises(ValueError):
            self.pos_service.checkout(PaymentMethod.INSTALLMENTS, installment_months=2)

    def test_legacy_sales_table_migration(self):
        """Verifica que una BD antigua sin columnas a meses migre y permita nuevas ventas sin error sales_legacy."""
        legacy_db = Path(self.temp_dir.name) / "legacy.db"
        conn = sqlite3.connect(legacy_db)
        conn.executescript(
            """
            CREATE TABLE products (
                id INTEGER PRIMARY KEY AUTOINCREMENT, sku TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
                brand TEXT NOT NULL, category TEXT NOT NULL, unit_price REAL NOT NULL,
                stock_units INTEGER DEFAULT 0, stock_ml REAL DEFAULT 0.0,
                bottle_capacity_ml REAL DEFAULT NULL, is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt_number TEXT UNIQUE NOT NULL,
                subtotal REAL NOT NULL,
                discount_total REAL NOT NULL DEFAULT 0.0,
                final_total REAL NOT NULL,
                payment_method TEXT NOT NULL CHECK (payment_method IN ('CASH', 'CARD', 'TRANSFER')),
                promo_code TEXT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE sale_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                product_name TEXT NOT NULL,
                variant_info TEXT NOT NULL,
                quantity REAL NOT NULL,
                unit_price REAL NOT NULL,
                line_subtotal REAL NOT NULL,
                line_discount REAL NOT NULL DEFAULT 0.0,
                line_total REAL NOT NULL,
                FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id)
            );
            INSERT INTO sales (receipt_number, subtotal, discount_total, final_total, payment_method)
            VALUES ('VEL-OLD-0001', 340.0, 0.0, 340.0, 'CASH');
            """
        )
        conn.close()

        init_database(legacy_db, seed_sample_data=True)
        prod_repo = ProductRepository(legacy_db)
        sales_repo = SalesRepository(legacy_db)
        old_sale = sales_repo.get_sale_by_receipt("VEL-OLD-0001")
        self.assertIsNotNone(old_sale)
        self.assertEqual(old_sale.surcharge_total, 0.0)
        self.assertIsNone(old_sale.installment_months)

        # Confirmar que una nueva venta inserta en sale_items sin error "no such table: main.sales_legacy"
        pricing = PricingService(prod_repo.get_discount_rules())
        inv = InventoryService(prod_repo)
        pos = POSService(prod_repo, sales_repo, pricing, inv)
        p = prod_repo.get_product_by_sku("FRAG-SELL-01")
        pos.add_to_cart(p, 2)
        new_sale = pos.checkout(PaymentMethod.INSTALLMENTS, installment_months=2)
        self.assertEqual(new_sale.final_total, 782.00)
        self.assertEqual(len(new_sale.items), 1)


if __name__ == "__main__":
    unittest.main()
