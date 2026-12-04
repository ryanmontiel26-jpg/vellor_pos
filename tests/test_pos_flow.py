"""Pruebas unitarias del flujo completo de venta en caja, casos límite y ticket."""

import sys
import tempfile
import uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
import sqlite3
import config
from database.db_init import init_database
from repositories.product_repository import ProductRepository
from repositories.sales_repository import SalesRepository
from services.pricing_service import PricingService
from services.inventory_service import InventoryService
from services.pos_service import POSService
from models.sale import PaymentMethod


class TestPOSFlow(unittest.TestCase):
    def setUp(self):
        self.shared_uri = f"file:mem_test_pos_{uuid.uuid4().hex}?mode=memory&cache=shared"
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

    def test_empty_cart_checkout_raises_error(self):
        """No permite cobrar un carrito vacío."""
        with self.assertRaises(ValueError):
            self.pos_service.checkout(PaymentMethod.CASH)

    def test_zero_or_negative_quantity_rejected(self):
        """Cantidades iguales a cero o negativas deben rechazarse."""
        prod = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        ok, _ = self.pos_service.add_to_cart(prod, quantity=0)
        self.assertFalse(ok)
        ok2, _ = self.pos_service.add_to_cart(prod, quantity=-5)
        self.assertFalse(ok2)

    def test_complete_multi_item_checkout_and_receipt(self):
        """Ejecuta una compra mixta (sellado + decant + calzado) con cupón y verifica el ticket."""
        p_sealed = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        p_decant = self.product_repo.get_product_by_sku("DEC-ROUGE-540")
        p_shoe = self.product_repo.get_product_by_sku("CALZ-DUNK-PANDA")

        self.pos_service.add_to_cart(p_sealed, quantity=1)
        self.pos_service.add_to_cart(p_decant, quantity=10.0)
        self.pos_service.add_to_cart(p_shoe, quantity=1, selected_size="US 10.0")

        self.assertEqual(len(self.pos_service.cart), 3)

        ok, promo_msg = self.pos_service.apply_promo_code("VELLOR10")
        self.assertTrue(ok, promo_msg)

        subtotal, discount, final_total = self.pos_service.get_totals()
        self.assertEqual(subtotal, 520.00)
        self.assertEqual(discount, 56.95)
        self.assertEqual(final_total, 463.05)

        sale = self.pos_service.checkout(PaymentMethod.CARD, notes="Cliente VIP")
        self.assertEqual(sale.final_total, 463.05)
        self.assertEqual(len(sale.items), 3)
        self.assertEqual(len(self.pos_service.cart), 0)

        receipt_file = config.RECEIPTS_DIR / f"{sale.receipt_number}.txt"
        self.assertTrue(receipt_file.exists())
        content = receipt_file.read_text(encoding="utf-8")
        self.assertIn("Vellor", content)
        self.assertIn(sale.receipt_number, content)
        self.assertIn("463.05", content)
        self.assertIn("Aventus", content)
        self.assertIn("Panda", content)

    def test_cart_item_update_and_removal(self):
        """Verifica la actualización de cantidad y eliminación de artículos del carrito."""
        p = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        self.pos_service.add_to_cart(p, quantity=1)
        self.assertEqual(len(self.pos_service.cart), 1)

        ok, _ = self.pos_service.update_quantity(0, 2)
        self.assertTrue(ok)
        self.assertEqual(self.pos_service.cart[0].quantity, 2)

        removed = self.pos_service.remove_from_cart(0)
        self.assertTrue(removed)
        self.assertEqual(len(self.pos_service.cart), 0)


if __name__ == "__main__":
    unittest.main()
