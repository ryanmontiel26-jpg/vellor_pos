"""Pruebas unitarias de reportes diarios, analítica y exportación CSV."""

import sys
import tempfile
import uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
import sqlite3
from datetime import datetime
import config
from database.db_init import init_database
from repositories.product_repository import ProductRepository
from repositories.sales_repository import SalesRepository
from services.pricing_service import PricingService
from services.inventory_service import InventoryService
from services.pos_service import POSService
from services.reporting_service import ReportingService
from models.sale import PaymentMethod


class TestReporting(unittest.TestCase):
    def setUp(self):
        self.shared_uri = f"file:mem_test_rep_{uuid.uuid4().hex}?mode=memory&cache=shared"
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
        self.reporting_service = ReportingService(self.sales_repo)

    def tearDown(self):
        config.RECEIPTS_DIR = self.orig_receipts_dir
        self.temp_dir.cleanup()
        self.anchor_conn.close()

    def test_daily_sales_summary_and_export(self):
        """Realiza múltiples ventas y verifica el corte diario y exportación CSV."""
        p_perfume = self.product_repo.get_product_by_sku("FRAG-SELL-01")
        p_shoe = self.product_repo.get_product_by_sku("CALZ-DUNK-PANDA")

        self.pos_service.add_to_cart(p_perfume, quantity=1)
        self.pos_service.checkout(PaymentMethod.CARD)

        self.pos_service.add_to_cart(p_shoe, quantity=1, selected_size="US 10.0")
        self.pos_service.checkout(PaymentMethod.CASH)

        today_str = datetime.now().strftime("%Y-%m-%d")
        summary = self.reporting_service.get_daily_summary(today_str)

        self.assertEqual(summary["total_transactions"], 2)
        self.assertEqual(summary["net_revenue"], 465.00)
        self.assertIn("CARD", summary["payment_methods"])
        self.assertIn("CASH", summary["payment_methods"])

        text_report = self.reporting_service.format_daily_summary_text(summary)
        self.assertIn("VELLOR POS - REPORTE DE CORTE DIARIO", text_report)
        self.assertIn("465.00", text_report)

        csv_path = self.reporting_service.export_sales_csv(today_str, output_dir=self.temp_dir.name)
        self.assertTrue(csv_path.exists())
        csv_content = csv_path.read_text(encoding="utf-8-sig")
        self.assertIn("Folio Ticket", csv_content)
        self.assertIn("Tarjeta", csv_content)
        self.assertIn("Efectivo", csv_content)


if __name__ == "__main__":
    unittest.main()
