"""Vista de Analítica y Reporte Diario de Ventas."""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from models.product import ProductType
from models.sale import PaymentMethod
from repositories.sales_repository import SalesRepository
from services.pos_service import POSService
from services.reporting_service import ReportingService
from ui.receipt_modal import ReceiptModal
from ui.theme import (
    ACCENT_GOLD, BORDER_SUBTLE, FONT_BODY, FONT_KPI, FONT_MONO,
    FONT_SMALL_BOLD, FONT_SUBTITLE, FONT_TITLE, PRIMARY,
    SURFACE, SURFACE_ALT, TEXT_MUTED, TEXT_PRIMARY,
    create_card, create_flat_button,
)


class ReportsView(ttk.Frame):
    def __init__(self, parent: ttk.Notebook, sales_repo: SalesRepository, reporting_service: ReportingService):
        super().__init__(parent, padding=16)
        self.sales_repo = sales_repo
        self.reporting_service = reporting_service

        self._build_ui()
        self.refresh_reports()

    def _build_ui(self):
        # Barra superior
        top_card = create_card(self, padding=14)
        top_card.pack(fill="x", pady=(0, 12))
        top_bar = top_card.body

        tk.Label(
            top_bar,
            text="Corte Diario y Analítica de Ventas",
            font=FONT_TITLE,
            bg=SURFACE,
            fg=TEXT_PRIMARY,
        ).pack(side="left")

        btn_group = tk.Frame(top_bar, bg=SURFACE)
        btn_group.pack(side="right")

        tk.Label(btn_group, text="Fecha (AAAA-MM-DD):", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 6))
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        ttk.Entry(btn_group, textvariable=self.date_var, width=13).pack(side="left", padx=(0, 8))

        create_flat_button(
            btn_group, text="Consultar Fecha", command=self.refresh_reports, variant="secondary", padx=12, pady=6, font=FONT_SMALL_BOLD
        ).pack(side="left", padx=(0, 8))
        create_flat_button(
            btn_group, text="Exportar CSV", command=self._export_csv, variant="primary", padx=14, pady=6, font=FONT_SMALL_BOLD
        ).pack(side="left")

        # Tarjetas KPI (4 columnas iguales)
        kpi_grid = ttk.Frame(self)
        kpi_grid.pack(fill="x", pady=(0, 12))
        for col in range(4):
            kpi_grid.columnconfigure(col, weight=1, uniform="kpi")

        self.kpi_tx_label = self._create_kpi_card(kpi_grid, 0, "TRANSACCIONES", "0", TEXT_PRIMARY)
        self.kpi_gross_label = self._create_kpi_card(kpi_grid, 1, "SUBTOTAL BRUTO", "$0.00", TEXT_PRIMARY)
        self.kpi_disc_label = self._create_kpi_card(kpi_grid, 2, "DESCUENTOS APLICADOS", "-$0.00", ACCENT_GOLD)
        self.kpi_net_label = self._create_kpi_card(kpi_grid, 3, "INGRESO NETO FINAL", "$0.00", PRIMARY)

        # Panel dividido inferior (Desglose e Historial)
        bottom_grid = ttk.Frame(self)
        bottom_grid.pack(fill="both", expand=True)
        bottom_grid.columnconfigure(0, weight=2, uniform="rep")
        bottom_grid.columnconfigure(1, weight=3, uniform="rep")
        bottom_grid.rowconfigure(0, weight=1)

        # Izquierda: Desglose de métricas
        left_card = create_card(bottom_grid, padding=14)
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        l_body = left_card.body

        tk.Label(l_body, text="Resumen Detallado", font=FONT_SUBTITLE, bg=SURFACE, fg=TEXT_PRIMARY).pack(anchor="w", pady=(0, 8))

        text_wrap = tk.Frame(l_body, bg=SURFACE_ALT, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        text_wrap.pack(fill="both", expand=True)

        self.breakdown_text = tk.Text(
            text_wrap,
            font=FONT_MONO,
            bg=SURFACE_ALT,
            fg=TEXT_PRIMARY,
            padx=12,
            pady=10,
            relief="flat",
            bd=0,
        )
        self.breakdown_text.pack(fill="both", expand=True)

        # Derecha: Historial de ventas
        right_card = create_card(bottom_grid, padding=14)
        right_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        r_body = right_card.body

        r_header = tk.Frame(r_body, bg=SURFACE)
        r_header.pack(fill="x", pady=(0, 8))
        tk.Label(r_header, text="Historial de Tickets", font=FONT_SUBTITLE, bg=SURFACE, fg=TEXT_PRIMARY).pack(side="left")
        create_flat_button(
            r_header,
            text="Ver Ticket Seleccionado",
            command=self._view_selected_receipt,
            variant="secondary",
            padx=12,
            pady=5,
            font=FONT_SMALL_BOLD,
        ).pack(side="right")

        table_wrap = tk.Frame(r_body, bg=SURFACE, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        table_wrap.pack(fill="both", expand=True)

        cols = ("receipt", "time", "payment", "promo", "final")
        self.sales_tree = ttk.Treeview(table_wrap, columns=cols, show="headings", selectmode="browse")
        self.sales_tree.heading("receipt", text="Folio Ticket")
        self.sales_tree.heading("time", text="Hora")
        self.sales_tree.heading("payment", text="Método")
        self.sales_tree.heading("promo", text="Cupón")
        self.sales_tree.heading("final", text="Total Neto")

        self.sales_tree.column("receipt", width=155, anchor="w")
        self.sales_tree.column("time", width=95, anchor="center")
        self.sales_tree.column("payment", width=105, anchor="center")
        self.sales_tree.column("promo", width=95, anchor="center")
        self.sales_tree.column("final", width=95, anchor="e")

        self.sales_tree.tag_configure("even", background=SURFACE)
        self.sales_tree.tag_configure("odd", background=SURFACE_ALT)

        s_scroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.sales_tree.yview)
        self.sales_tree.configure(yscrollcommand=s_scroll.set)
        self.sales_tree.pack(side="left", fill="both", expand=True)
        s_scroll.pack(side="right", fill="y")

        self.sales_tree.bind("<Double-1>", lambda e: self._view_selected_receipt())

    def _create_kpi_card(self, parent: ttk.Frame, col: int, title: str, init_val: str, fg: str) -> tk.Label:
        padx = (0, 8) if col == 0 else ((8, 0) if col == 3 else (8, 8))
        card = create_card(parent, padding=14)
        card.grid(row=0, column=col, sticky="nsew", padx=padx)
        body = card.body

        tk.Label(body, text=title, font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(anchor="w")
        val_label = tk.Label(body, text=init_val, font=FONT_KPI, bg=SURFACE, fg=fg)
        val_label.pack(anchor="w", pady=(6, 0))
        return val_label

    def refresh_reports(self):
        """Consulta métricas de la fecha elegida e historial de ventas."""
        target_date = self.date_var.get().strip() or None
        summary = self.reporting_service.get_daily_summary(target_date)

        self.kpi_tx_label.config(text=str(summary["total_transactions"]))
        self.kpi_gross_label.config(text=f"${summary['gross_subtotal']:.2f}")
        self.kpi_disc_label.config(text=f"-${summary['total_discounts']:.2f}")
        self.kpi_net_label.config(text=f"${summary['net_revenue']:.2f}")

        self.breakdown_text.config(state="normal")
        self.breakdown_text.delete("1.0", "end")

        lines = [f"MÉTODOS DE PAGO ({summary['date']})", "-" * 42]
        if not summary["payment_methods"]:
            lines.append("  (Sin ventas registradas)")
        else:
            for method, data in summary["payment_methods"].items():
                try:
                    m_label = PaymentMethod(method).display_name
                except ValueError:
                    m_label = method
                lines.append(f"  • {m_label:<14} ({data['count']})  ${data['total']:.2f}")

        lines.extend(["", "INGRESOS POR CATEGORÍA", "-" * 42])
        if not summary["categories"]:
            lines.append("  (Sin artículos vendidos)")
        else:
            for cat, data in summary["categories"].items():
                try:
                    c_label = ProductType(cat).display_name
                except ValueError:
                    c_label = cat
                lines.append(f"  • {c_label:<18} ({data['items_sold']}) ${data['revenue']:.2f}")

        lines.extend(["", "PRODUCTOS MÁS VENDIDOS", "-" * 42])
        if not summary["top_selling_items"]:
            lines.append("  (Sin ventas registradas)")
        else:
            for i, item in enumerate(summary["top_selling_items"], start=1):
                lines.append(f"  {i}. {item['product_name']}")
                lines.append(f"     {item['variant_info']} • Cant: {item['total_qty']} -> ${item['total_revenue']:.2f}")

        self.breakdown_text.insert("1.0", "\n".join(lines))
        self.breakdown_text.config(state="disabled")

        # Historial filtrado por fecha (o recientes)
        self.sales_tree.delete(*self.sales_tree.get_children())
        recent_sales = self.sales_repo.get_recent_sales(limit=100, target_date=target_date)
        for idx, s in enumerate(recent_sales):
            time_str = s.created_at.strftime("%H:%M:%S") if s.created_at else "N/D"
            tag = "even" if idx % 2 == 0 else "odd"
            method_display = s.payment_method.display_name
            if s.payment_method == PaymentMethod.INSTALLMENTS and s.installment_months:
                method_display = f"A meses ({s.installment_months}m)"
            self.sales_tree.insert(
                "",
                "end",
                iid=s.receipt_number,
                tags=(tag,),
                values=(
                    s.receipt_number,
                    time_str,
                    method_display,
                    s.promo_code or "—",
                    f"${s.final_total:.2f}",
                ),
            )

    def _view_selected_receipt(self):
        selected = self.sales_tree.selection()
        if not selected:
            messagebox.showinfo("Seleccionar Ticket", "Selecciona una venta del historial para ver su ticket.", parent=self)
            return
        receipt_no = selected[0]
        sale = self.sales_repo.get_sale_by_receipt(receipt_no)
        if not sale:
            messagebox.showerror("Error", f"No se encontró el ticket {receipt_no}.", parent=self)
            return

        pos_service = POSService(None, None, None, None)  # type: ignore[arg-type]
        receipt_text = pos_service.format_receipt_text(sale)
        ReceiptModal(self.winfo_toplevel(), receipt_text, sale.receipt_number)

    def _export_csv(self):
        target_date = self.date_var.get().strip() or None
        try:
            csv_path = self.reporting_service.export_sales_csv(target_date)
            messagebox.showinfo(
                "Exportación Completada",
                f"El reporte de ventas se exportó exitosamente a:\n{csv_path}",
                parent=self,
            )
        except Exception as e:
            messagebox.showerror("Error al Exportar", str(e), parent=self)
