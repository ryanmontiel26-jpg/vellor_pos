"""Pruebas unitarias de precios, descuentos por volumen y códigos promocionales."""

import sys
import uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
import sqlite3
from database.db_init import init_database
from repositories.product_repository import ProductRepository
from services.pricing_service import PricingService
from models.sale import CartItem


class TestPricingDiscounts(unittest.TestCase):
    def setUp(self):
        self.shared_uri = f"file:mem_test_pricing_{uuid.uuid4().hex}?mode=memory&cache=shared"
        self.anchor_conn = sqlite3.connect(self.shared_uri, uri=True)
        self.anchor_conn.execute("PRAGMA foreign_keys = ON;")

        init_database(self.shared_uri, seed_sample_data=True)
        self.product_repo = ProductRepository(self.shared_uri)
        self.rules = self.product_repo.get_discount_rules()
        self.pricing_service = PricingService(self.rules)

    def tearDown(self):
        self.anchor_conn.close()

    def test_decant_below_tier_has_zero_discount(self):
        """Un decant de 5ml está por debajo del umbral de 10ml (0% descuento)."""
        product = self.product_repo.get_product_by_sku("DEC-ROUGE-540")
        item = CartItem(
            product=product,
            variant_info="Decant 5.0 ml",
            quantity=5.0,
            unit_price=product.unit_price,
        )
        subtotal, discount, total = self.pricing_service.calculate_totals([item])
        self.assertEqual(subtotal, 27.50)
        self.assertEqual(discount, 0.0)
        self.assertEqual(total, 27.50)

    def test_decant_tier1_volume_discount(self):
        """Un decant de 10ml activa el descuento de nivel 1 (10%)."""
        product = self.product_repo.get_product_by_sku("DEC-ROUGE-540")
        item = CartItem(
            product=product,
            variant_info="Decant 10.0 ml",
            quantity=10.0,
            unit_price=product.unit_price,
        )
        subtotal, discount, total = self.pricing_service.calculate_totals([item])
        self.assertEqual(subtotal, 55.00)
        self.assertEqual(discount, 5.50)
        self.assertEqual(total, 49.50)

    def test_decant_tier2_volume_discount(self):
        """Un decant de 20ml activa el descuento de nivel 2 (15%)."""
        product = self.product_repo.get_product_by_sku("DEC-ROUGE-540")
        item = CartItem(
            product=product,
            variant_info="Decant 20.0 ml",
            quantity=20.0,
            unit_price=product.unit_price,
        )
        subtotal, discount, total = self.pricing_service.calculate_totals([item])
        self.assertEqual(subtotal, 110.00)
        self.assertEqual(discount, 16.50)
        self.assertEqual(total, 93.50)

    def test_sneaker_multi_pair_bulk_discount(self):
        """Comprar 2 pares de calzado activa el 5% de descuento por volumen."""
        product = self.product_repo.get_product_by_sku("CALZ-DUNK-PANDA")
        item = CartItem(
            product=product,
            variant_info="Talla US 10.0",
            quantity=2.0,
            unit_price=product.unit_price,
            selected_size="US 10.0",
        )
        subtotal, discount, total = self.pricing_service.calculate_totals([item])
        self.assertEqual(subtotal, 250.00)
        self.assertEqual(discount, 12.50)
        self.assertEqual(total, 237.50)

    def test_order_promo_code_percentage(self):
        """El cupón VELLOR10 aplica 10% de descuento al saldo de la orden."""
        product = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        item = CartItem(
            product=product,
            variant_info="Botella Sellada",
            quantity=1.0,
            unit_price=product.unit_price,
        )
        promo = self.product_repo.get_discount_by_promo("VELLOR10")
        self.assertIsNotNone(promo)

        subtotal, discount, total = self.pricing_service.calculate_totals([item], promo_rule=promo)
        self.assertEqual(subtotal, 340.00)
        self.assertEqual(discount, 34.00)
        self.assertEqual(total, 306.00)

    def test_order_promo_flat_amount(self):
        """El cupón WELCOME20 aplica $20.00 fijos de descuento."""
        product = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        item = CartItem(
            product=product,
            variant_info="Botella Sellada",
            quantity=1.0,
            unit_price=product.unit_price,
        )
        promo = self.product_repo.get_discount_by_promo("WELCOME20")
        subtotal, discount, total = self.pricing_service.calculate_totals([item], promo_rule=promo)
        self.assertEqual(subtotal, 340.00)
        self.assertEqual(discount, 20.00)
        self.assertEqual(total, 320.00)


if __name__ == "__main__":
    unittest.main()
