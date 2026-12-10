"""Pruebas unitarias de inventario, transacciones atómicas en SQLite y deducción de stock."""

import sys
import uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
import sqlite3
from database.db_init import init_database
from repositories.product_repository import ProductRepository
from repositories.sales_repository import SalesRepository, InsufficientStockError
from services.pricing_service import PricingService
from services.inventory_service import InventoryService
from services.pos_service import POSService
from models.product import ProductType
from models.sale import PaymentMethod


class TestInventoryAtomic(unittest.TestCase):
    def setUp(self):
        """Crea una base de datos SQLite aislada en memoria para cada prueba."""
        self.shared_uri = f"file:mem_test_inv_{uuid.uuid4().hex}?mode=memory&cache=shared"
        self.anchor_conn = sqlite3.connect(self.shared_uri, uri=True)
        self.anchor_conn.execute("PRAGMA foreign_keys = ON;")

        init_database(self.shared_uri, seed_sample_data=True)

        self.product_repo = ProductRepository(self.shared_uri)
        self.sales_repo = SalesRepository(self.shared_uri)
        self.pricing_service = PricingService(self.product_repo.get_discount_rules())
        self.inventory_service = InventoryService(self.product_repo)
        self.pos_service = POSService(
            self.product_repo, self.sales_repo, self.pricing_service, self.inventory_service
        )

    def tearDown(self):
        self.anchor_conn.close()

    def test_deduct_sealed_perfume_stock(self):
        """Verifica que el stock de botellas selladas se descuenta correctamente al cobrar."""
        product = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        self.assertIsNotNone(product)
        self.assertEqual(product.stock_units, 4)

        success, msg = self.pos_service.add_to_cart(product, quantity=2)
        self.assertTrue(success, msg)

        sale = self.pos_service.checkout(PaymentMethod.CARD)
        self.assertEqual(sale.subtotal, 680.00)

        refreshed = self.product_repo.get_product_by_id(product.id)
        self.assertEqual(refreshed.stock_units, 2)

    def test_deduct_decant_milliliters(self):
        """Verifica el descuento exacto en mililitros de la botella madre."""
        product = self.product_repo.get_product_by_sku("DEC-ROUGE-540")
        self.assertIsNotNone(product)
        self.assertEqual(product.stock_ml, 65.0)

        success, msg = self.pos_service.add_to_cart(product, quantity=10.0)
        self.assertTrue(success, msg)

        self.pos_service.checkout(PaymentMethod.CASH)

        refreshed = self.product_repo.get_product_by_id(product.id)
        self.assertEqual(refreshed.stock_ml, 55.0)

    def test_deduct_footwear_specific_size(self):
        """Verifica que solo se descuente el stock de la talla de calzado seleccionada."""
        product = self.product_repo.get_product_by_sku("CALZ-DUNK-PANDA")
        self.assertIsNotNone(product)

        size_95 = next(s for s in product.sizes if s.size == "US 9.5")
        self.assertEqual(size_95.stock, 1)

        success, msg = self.pos_service.add_to_cart(product, quantity=1, selected_size="US 9.5")
        self.assertTrue(success, msg)

        self.pos_service.checkout(PaymentMethod.TRANSFER)

        refreshed = self.product_repo.get_product_by_id(product.id)
        refreshed_95 = next(s for s in refreshed.sizes if s.size == "US 9.5")
        refreshed_90 = next(s for s in refreshed.sizes if s.size == "US 9.0")

        self.assertEqual(refreshed_95.stock, 0)
        self.assertEqual(refreshed_90.stock, 3)

    def test_prevent_overselling_sealed(self):
        """Intentar vender más botellas selladas de las disponibles debe fallar."""
        product = self.product_repo.get_product_by_sku("FRAG-SELL-04")  # stock: 1
        self.assertEqual(product.stock_units, 1)

        success, msg = self.pos_service.add_to_cart(product, quantity=2)
        self.assertFalse(success)
        self.assertIn("Botellas insuficientes", msg)

    def test_atomic_rollback_on_insufficient_stock(self):
        """Simula concurrencia para comprobar que toda la venta se revierte si falla un artículo."""
        p1 = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        p2 = self.product_repo.get_product_by_sku("FRAG-SELL-04")

        self.pos_service.add_to_cart(p1, quantity=2)
        self.pos_service.add_to_cart(p2, quantity=1)

        # Simula otra caja vendiendo la última unidad de p2 antes del cobro
        conn = sqlite3.connect(self.shared_uri, uri=True)
        conn.execute("UPDATE products SET stock_units = 0 WHERE id = ?", (p2.id,))
        conn.commit()
        conn.close()

        with self.assertRaises(InsufficientStockError):
            self.pos_service.checkout(PaymentMethod.CASH)

        # El stock de p1 NO debe haberse descontado (sigue en 4)
        p1_refreshed = self.product_repo.get_product_by_id(p1.id)
        self.assertEqual(p1_refreshed.stock_units, 4)

    def test_restock_operations(self):
        """Verifica el reabastecimiento para botellas selladas, decants en ml y tallas."""
        p_sealed = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        self.inventory_service.restock(p_sealed.id, quantity=5)
        self.assertEqual(self.product_repo.get_product_by_id(p_sealed.id).stock_units, 9)

        p_decant = self.product_repo.get_product_by_sku("DEC-ROUGE-540")
        self.inventory_service.restock(p_decant.id, quantity=35.0)
        self.assertEqual(self.product_repo.get_product_by_id(p_decant.id).stock_ml, 100.0)

        p_shoe = self.product_repo.get_product_by_sku("CALZ-DUNK-PANDA")
        self.inventory_service.restock(p_shoe.id, quantity=4, size="US 9.5")
        refreshed_shoe = self.product_repo.get_product_by_id(p_shoe.id)
        size_95 = next(s for s in refreshed_shoe.sizes if s.size == "US 9.5")
        self.assertEqual(size_95.stock, 5)

    def test_register_new_product(self):
        """Verifica el alta de un nuevo producto con validación de SKU duplicado."""
        new_id = self.inventory_service.register_product(
            sku="FRAG-NEW-99",
            name="Sauvage Elixir (60ml)",
            brand="Dior",
            category=ProductType.FRAGRANCE_SEALED,
            unit_price=195.00,
            stock_units=6,
            bottle_capacity_ml=60.0,
        )
        self.assertGreater(new_id, 0)
        created = self.product_repo.get_product_by_sku("FRAG-NEW-99")
        self.assertIsNotNone(created)
        self.assertEqual(created.stock_units, 6)

    def test_update_product_price_preserves_history_and_updates_new_sales(self):
        """Verifica actualización de precio sin duplicar producto ni alterar ventas pasadas."""
        initial_count = len(self.inventory_service.get_catalog())
        product = self.product_repo.get_product_by_sku("FRAG-SELL-01")  # $340.00
        self.assertEqual(product.unit_price, 340.00)

        # 1. Registrar venta histórica al precio original ($340.00)
        self.pos_service.add_to_cart(product, quantity=1)
        old_sale = self.pos_service.checkout(PaymentMethod.CASH)
        self.assertEqual(old_sale.final_total, 340.00)

        # 2. Actualizar precio a $399.50 MXN
        updated, prev_price = self.inventory_service.update_product_price(product.id, 399.50)
        self.assertEqual(prev_price, 340.00)
        self.assertEqual(updated.unit_price, 399.50)
        self.assertEqual(len(self.inventory_service.get_catalog()), initial_count)

        # 3. Venta histórica debe permanecer intacta en $340.00
        loaded_old = self.sales_repo.get_sale_by_receipt(old_sale.receipt_number)
        self.assertEqual(loaded_old.final_total, 340.00)
        self.assertEqual(loaded_old.items[0].unit_price, 340.00)

        # 4. Nueva venta debe usar el precio actualizado ($399.50)
        self.pos_service.add_to_cart(updated, quantity=1)
        new_sale = self.pos_service.checkout(PaymentMethod.CARD)
        self.assertEqual(new_sale.final_total, 399.50)
        self.assertEqual(new_sale.items[0].unit_price, 399.50)

    def test_update_product_price_rejects_invalid_values(self):
        """Rechaza precios vacíos, texto, cero, negativos, NaN/inf o ID inexistente."""
        product = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        for bad_val in ("", "abc", 0, -25.0, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                self.inventory_service.update_product_price(product.id, bad_val)

        # El precio original no debe haber cambiado
        self.assertEqual(self.product_repo.get_product_by_id(product.id).unit_price, 340.00)

        with self.assertRaises(ValueError):
            self.inventory_service.update_product_price(999999, 100.0)


if __name__ == "__main__":
    unittest.main()
