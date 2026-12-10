"""Servicio de analítica, corte del día y exportación a CSV."""

import csv
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

import config
from models.product import ProductType
from models.sale import PaymentMethod
from repositories.sales_repository import SalesRepository


class ReportingService:
    def __init__(self, sales_repo: SalesRepository):
        self.sales_repo = sales_repo

    def get_daily_summary(self, target_date: Optional[str] = None) -> dict:
        """Obtiene métricas de ventas para una fecha específica (hoy por defecto)."""
        return self.sales_repo.get_daily_sales_summary(target_date)

    def get_analytics_charts_data(self, days: Optional[int] = None, target_date: Optional[str] = None) -> dict:
        """Obtiene datos preparados para las gráficas de ventas (ingresos, top productos, métodos)."""
        raw = self.sales_repo.get_analytics_data(days=days, target_date=target_date)
        for item in raw["payment_distribution"]:
            item["label"] = self._translate_payment(item["method"])
        return raw

    @staticmethod
    def _translate_category(cat_key: str) -> str:
        try:
            return ProductType(cat_key).display_name
        except ValueError:
            return cat_key

    @staticmethod
    def _translate_payment(pay_key: str) -> str:
        try:
            return PaymentMethod(pay_key).display_name
        except ValueError:
            return pay_key

    def format_daily_summary_text(self, summary: dict) -> str:
        """Da formato legible al corte diario para consola o visor."""
        divider = "=" * 60
        subdivider = "-" * 60

        lines = [
            divider,
            f"{'VELLOR POS - REPORTE DE CORTE DIARIO':^60}",
            f"{'Fecha: ' + summary['date']:^60}",
            divider,
            f"Transacciones Completadas:     {summary['total_transactions']}",
            f"Subtotal Bruto:                ${summary['gross_subtotal']:.2f}",
            f"Descuentos Otorgados:          ${summary['total_discounts']:.2f}",
            f"Recargos (A meses +15%):       ${summary.get('total_surcharges', 0.0):.2f}",
            f"Ingreso Neto Final:            ${summary['net_revenue']:.2f}",
            subdivider,
            "INGRESOS POR MÉTODO DE PAGO:",
        ]

        if not summary["payment_methods"]:
            lines.append("  (Sin transacciones registradas para esta fecha)")
        else:
            for method, data in summary["payment_methods"].items():
                label = self._translate_payment(method)
                lines.append(f"  • {label:<14} Ventas: {data['count']:<4} Total: ${data['total']:.2f}")

        lines.extend([
            subdivider,
            "INGRESOS POR CATEGORÍA:",
        ])
        if not summary["categories"]:
            lines.append("  (Sin artículos vendidos)")
        else:
            for cat, data in summary["categories"].items():
                label = self._translate_category(cat)
                lines.append(f"  • {label:<22} Artículos: {data['items_sold']:<4} Total: ${data['revenue']:.2f}")

        lines.extend([
            subdivider,
            "PRODUCTOS MÁS VENDIDOS:",
        ])
        if not summary["top_selling_items"]:
            lines.append("  (Sin artículos vendidos)")
        else:
            for i, item in enumerate(summary["top_selling_items"], start=1):
                lines.append(
                    f"  {i}. {item['product_name']} ({item['variant_info']}) "
                    f"- Cant.: {item['total_qty']} | Ingreso: ${item['total_revenue']:.2f}"
                )

        lines.append(divider)
        return "\n".join(lines)

    def export_sales_csv(
        self,
        target_date: Optional[str] = None,
        output_dir: Optional[Union[str, Path]] = None,
    ) -> Path:
        """Exporta las ventas del día indicado a un archivo CSV."""
        date_str = target_date or datetime.now().strftime("%Y-%m-%d")
        dest_dir = Path(output_dir or config.RECEIPTS_DIR)
        dest_dir.mkdir(parents=True, exist_ok=True)
        csv_file = dest_dir / f"reporte_ventas_{date_str}.csv"

        day_sales = self.sales_repo.get_recent_sales(limit=500, target_date=date_str)

        with open(csv_file, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                "Folio Ticket",
                "Fecha y Hora",
                "Subtotal",
                "Descuento Total",
                "Recargo (+15%)",
                "Total Final",
                "Método de Pago",
                "Meses",
                "Mensualidad",
                "Código Promo",
                "Notas",
            ])
            for s in day_sales:
                writer.writerow([
                    s.receipt_number,
                    s.created_at.strftime("%Y-%m-%d %H:%M:%S") if s.created_at else "",
                    f"{s.subtotal:.2f}",
                    f"{s.discount_total:.2f}",
                    f"{s.surcharge_total:.2f}",
                    f"{s.final_total:.2f}",
                    s.payment_method.display_name,
                    s.installment_months or "",
                    f"{s.monthly_payment:.2f}" if s.monthly_payment else "",
                    s.promo_code or "",
                    s.notes or "",
                ])

        return csv_file
