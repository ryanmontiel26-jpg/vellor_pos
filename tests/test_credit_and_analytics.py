"""Pruebas unitarias para créditos/abonos con historial, familias olfativas y analítica."""

import sys
import tempfile
import uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
import sqlite3
import config
from database.db_init import init_database
from models.credit import CreditActionType, CreditStatus
from models.product import ProductType
from models.sale import PaymentMethod
from repositories.credit_repository import CreditRepository
from repositories.product_repository import ProductRepository
from repositories.sales_repository import SalesRepository
from services.credit_service import CreditService
from services.inventory_service import InventoryService
from services.pos_service import POSService
from services.pricing_service import PricingService
from services.reporting_service import ReportingService


class TestCreditAndAnalytics(unittest.TestCase):
    def setUp(self):
        self.shared_uri = f"file:mem_test_cred_{uuid.uuid4().hex}?mode=memory&cache=shared"
        self.anchor_conn = sqlite3.connect(self.shared_uri, uri=True)
        self.anchor_conn.execute("PRAGMA foreign_keys = ON;")

        self.temp_dir = tempfile.TemporaryDirectory()
        self.orig_receipts_dir = config.RECEIPTS_DIR
        config.RECEIPTS_DIR = Path(self.temp_dir.name)

        init_database(self.shared_uri, seed_sample_data=True)
        self.product_repo = ProductRepository(self.shared_uri)
        self.sales_repo = SalesRepository(self.shared_uri)
        self.credit_repo = CreditRepository(self.shared_uri)
        self.pricing_service = PricingService(self.product_repo.get_discount_rules())
        self.inventory_service = InventoryService(self.product_repo)
        self.credit_service = CreditService(self.credit_repo)
        self.pos_service = POSService(
            self.product_repo, self.sales_repo, self.pricing_service, self.inventory_service
        )
        self.reporting_service = ReportingService(self.sales_repo)

    def tearDown(self):
        config.RECEIPTS_DIR = self.orig_receipts_dir
        self.temp_dir.cleanup()
        self.anchor_conn.close()

    def test_olfactory_family_seeded_and_custom_registration(self):
        """Verifica familias olfativas precargadas y alta de producto con familia personalizada."""
        aventus = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        self.assertEqual(aventus.olfactory_family, "Amaderada")

        dunk = self.product_repo.get_product_by_sku("CALZ-DUNK-PANDA")
        self.assertEqual(dunk.olfactory_family, "N/A")

        new_id = self.inventory_service.register_product(
            sku="FRAG-CUSTOM-01",
            name="Oud Wood Intense Extrait",
            brand="Tom Ford",
            category=ProductType.FRAGRANCE_SEALED,
            unit_price=390.00,
            olfactory_family="Oud / Resinosa",
            stock_units=3,
            bottle_capacity_ml=50.0,
        )
        created = self.product_repo.get_product_by_id(new_id)
        self.assertEqual(created.olfactory_family, "Oud / Resinosa")

    def test_credit_account_created_on_installments_and_movement_history(self):
        """Verifica apertura automática, abonos, ajustes, validación negativa e historial."""
        p_aventus = self.product_repo.get_product_by_sku("FRAG-SELL-01")  # 2 * 340 = 680 -> +15% = 782
        self.pos_service.add_to_cart(p_aventus, 2)
        sale = self.pos_service.checkout(
            PaymentMethod.INSTALLMENTS, installment_months=3, notes="María López"
        )

        accounts = self.credit_service.list_accounts()
        self.assertEqual(len(accounts), 1)
        acc = accounts[0]
        self.assertEqual(acc.receipt_number, sale.receipt_number)
        self.assertEqual(acc.customer_name, "María López")
        self.assertEqual(acc.original_total, 782.00)
        self.assertEqual(acc.remaining_balance, 782.00)
        self.assertEqual(acc.status, CreditStatus.ACTIVE)
        self.assertEqual(len(acc.history), 1)
        self.assertEqual(acc.history[0].action_type, CreditActionType.OPENING)

        # 1. Abono parcial de $300.00
        acc = self.credit_service.register_payment(acc.id, 300.00, note="Primer abono efectivo")
        self.assertEqual(acc.remaining_balance, 482.00)
        self.assertEqual(acc.status, CreditStatus.ACTIVE)

        # 2. Descuento de $32.00
        acc = self.credit_service.apply_adjustment(acc.id, CreditActionType.DISCOUNT, 32.00, note="Descuento cliente")
        self.assertEqual(acc.remaining_balance, 450.00)

        # 3. Intentar sobrepago o descuento mayor al saldo debe fallar sin dejar saldo negativo
        with self.assertRaises(ValueError):
            self.credit_service.register_payment(acc.id, 500.00)
        with self.assertRaises(ValueError):
            self.credit_service.apply_adjustment(acc.id, CreditActionType.DISCOUNT, 460.00)

        # 4. No se puede marcar Liquidado mientras haya saldo pendiente
        with self.assertRaises(ValueError):
            self.credit_service.change_status(acc.id, CreditStatus.SETTLED)

        # 5. Liquidar el saldo restante ($450.00) -> status cambia automáticamente a SETTLED
        acc = self.credit_service.register_payment(acc.id, 450.00, note="Liquidación final")
        self.assertEqual(acc.remaining_balance, 0.0)
        self.assertEqual(acc.status, CreditStatus.SETTLED)
        self.assertEqual(len(acc.history), 4)  # OPENING + PAYMENT + DISCOUNT + PAYMENT

        # Verificar campos de auditoría del movimiento más reciente
        latest_mv = acc.history[0]
        self.assertEqual(latest_mv.action_type, CreditActionType.PAYMENT)
        self.assertEqual(latest_mv.amount_delta, -450.00)
        self.assertEqual(latest_mv.previous_balance, 450.00)
        self.assertEqual(latest_mv.new_balance, 0.0)
        self.assertEqual(latest_mv.note, "Liquidación final")
        self.assertIsNotNone(latest_mv.created_at)

    def test_analytics_data_empty_and_populated(self):
        """Verifica agregados para matplotlib en estado vacío y con ventas de varios métodos."""
        empty_data = self.reporting_service.get_analytics_charts_data(days=30)
        self.assertEqual(empty_data["revenue_over_time"], [])
        self.assertEqual(empty_data["top_products"], [])
        self.assertEqual(empty_data["payment_distribution"], [])

        p_aventus = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        p_shoe = self.product_repo.get_product_by_sku("CALZ-DUNK-PANDA")

        self.pos_service.add_to_cart(p_shoe, 1, selected_size="US 10.0")
        self.pos_service.checkout(PaymentMethod.CASH)

        self.pos_service.add_to_cart(p_aventus, 2)
        self.pos_service.checkout(PaymentMethod.INSTALLMENTS, installment_months=2)

        populated = self.reporting_service.get_analytics_charts_data(days=30)
        self.assertEqual(len(populated["revenue_over_time"]), 1)
        self.assertEqual(populated["revenue_over_time"][0]["revenue"], 907.00)  # 125 + 782
        self.assertEqual(len(populated["top_products"]), 2)
        methods = {p["method"] for p in populated["payment_distribution"]}
        self.assertEqual(methods, {"CASH", "INSTALLMENTS"})


if __name__ == "__main__":
    unittest.main()
