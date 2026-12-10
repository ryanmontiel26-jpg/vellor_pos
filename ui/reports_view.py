"""Vista de Analítica con gráficas matplotlib y Corte Diario de Ventas."""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from typing import Optional

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from models.product import ProductType
from models.sale import PaymentMethod
from repositories.product_repository import ProductRepository
from repositories.sales_repository import SalesRepository
from services.pos_service import POSService
from services.reporting_service import ReportingService
from ui.receipt_modal import ReceiptModal, download_receipt_dialog
from ui.theme import (
    ACCENT_GOLD, BORDER_SUBTLE, FONT_BODY, FONT_KPI, FONT_MONO,
    FONT_SMALL_BOLD, FONT_SUBTITLE, FONT_TITLE, PRIMARY,
    SURFACE, SURFACE_ALT, TEXT_MUTED, TEXT_PRIMARY,
    create_card, create_flat_button,
)

PERIOD_FILTERS = {
    "Últimos 7 días": 7,
    "Últimos 30 días": 30,
    "Todo el historial": None,
    "Fecha específica": 0,
}


class ReportsView(ttk.Frame):
    def __init__(
        self,
        parent: ttk.Notebook,
        sales_repo: SalesRepository,
        reporting_service: ReportingService,
        product_repo: Optional[ProductRepository] = None,
    ):
        super().__init__(parent, padding=16)
        self.sales_repo = sales_repo
        self.reporting_service = reporting_service
        self.product_repo = product_repo

        self._build_ui()
        self.refresh_reports()

    def _build_ui(self):
        # Barra superior de filtros y acciones
        top_card = create_card(self, padding=12)
        top_card.pack(fill="x", pady=(0, 10))
        top_bar = top_card.body

        tk.Label(
            top_bar,
            text="Analítica de Ventas y Corte Diario",
            font=FONT_TITLE,
            bg=SURFACE,
            fg=TEXT_PRIMARY,
        ).pack(side="left")

        btn_group = tk.Frame(top_bar, bg=SURFACE)
        btn_group.pack(side="right")

        tk.Label(btn_group, text="Periodo Gráficas:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.period_var = tk.StringVar(value="Últimos 30 días")
        period_combo = ttk.Combobox(
            btn_group,
            textvariable=self.period_var,
            values=list(PERIOD_FILTERS.keys()),
            state="readonly",
            width=18,
        )
        period_combo.pack(side="left", padx=(0, 10))
        period_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_reports())

        tk.Label(btn_group, text="Fecha Corte:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        ttk.Entry(btn_group, textvariable=self.date_var, width=12).pack(side="left", padx=(0, 8))

        create_flat_button(
            btn_group, text="Actualizar", command=self.refresh_reports, variant="secondary", padx=12, pady=6, font=FONT_SMALL_BOLD
        ).pack(side="left", padx=(0, 8))
        create_flat_button(
            btn_group, text="Exportar CSV", command=self._export_csv, variant="primary", padx=14, pady=6, font=FONT_SMALL_BOLD
        ).pack(side="left")

        # Tarjetas KPI (4 columnas iguales)
        kpi_grid = ttk.Frame(self)
        kpi_grid.pack(fill="x", pady=(0, 10))
        for col in range(4):
            kpi_grid.columnconfigure(col, weight=1, uniform="kpi")

        self.kpi_tx_label = self._create_kpi_card(kpi_grid, 0, "TRANSACCIONES (DÍA)", "0", TEXT_PRIMARY)
        self.kpi_gross_label = self._create_kpi_card(kpi_grid, 1, "SUBTOTAL BRUTO (DÍA)", "$0.00", TEXT_PRIMARY)
        self.kpi_disc_label = self._create_kpi_card(kpi_grid, 2, "DESCUENTOS (DÍA)", "-$0.00", ACCENT_GOLD)
        self.kpi_net_label = self._create_kpi_card(kpi_grid, 3, "INGRESO NETO (DÍA)", "$0.00", PRIMARY)

        # Sub-pestañas: Gráficas Matplotlib | Corte Diario e Historial
        self.sub_notebook = ttk.Notebook(self)
        self.sub_notebook.pack(fill="both", expand=True)

        # Sub-pestaña 1: Gráficas Matplotlib embebidas
        charts_tab = ttk.Frame(self.sub_notebook, padding=(0, 8, 0, 0))
        self.sub_notebook.add(charts_tab, text="  Gráficas de Analítica  ")

        charts_card = create_card(charts_tab, padding=10)
        charts_card.pack(fill="both", expand=True)
        self.figure = Figure(figsize=(11.5, 4.6), dpi=100, facecolor=SURFACE)
        self.canvas = FigureCanvasTkAgg(self.figure, master=charts_card.body)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        # Sub-pestaña 2: Corte Diario e Historial
        detail_tab = ttk.Frame(self.sub_notebook, padding=(0, 8, 0, 0))
        self.sub_notebook.add(detail_tab, text="  Resumen e Historial de Tickets  ")

        detail_tab.columnconfigure(0, weight=2, uniform="rep")
        detail_tab.columnconfigure(1, weight=3, uniform="rep")
        detail_tab.rowconfigure(0, weight=1)

        left_card = create_card(detail_tab, padding=14)
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        l_body = left_card.body

        tk.Label(l_body, text="Resumen Detallado del Día", font=FONT_SUBTITLE, bg=SURFACE, fg=TEXT_PRIMARY).pack(anchor="w", pady=(0, 8))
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

        right_card = create_card(detail_tab, padding=14)
        right_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        r_body = right_card.body

        r_header = tk.Frame(r_body, bg=SURFACE)
        r_header.pack(fill="x", pady=(0, 8))
        tk.Label(r_header, text="Historial de Tickets", font=FONT_SUBTITLE, bg=SURFACE, fg=TEXT_PRIMARY).pack(side="left")

        r_actions = tk.Frame(r_header, bg=SURFACE)
        r_actions.pack(side="right")
        create_flat_button(
            r_actions,
            text="Descargar Ticket",
            command=self._download_selected_receipt,
            variant="accent",
            padx=12,
            pady=5,
            font=FONT_SMALL_BOLD,
        ).pack(side="right", padx=(6, 0))
        create_flat_button(
            r_actions,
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
        self.sales_tree.column("payment", width=120, anchor="center")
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
        card = create_card(parent, padding=12)
        card.grid(row=0, column=col, sticky="nsew", padx=padx)
        body = card.body

        tk.Label(body, text=title, font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(anchor="w")
        val_label = tk.Label(body, text=init_val, font=FONT_KPI, bg=SURFACE, fg=fg)
        val_label.pack(anchor="w", pady=(4, 0))
        return val_label

    def refresh_reports(self):
        """Consulta métricas de la fecha elegida, historial y redibuja gráficas matplotlib."""
        target_date = self.date_var.get().strip() or None
        summary = self.reporting_service.get_daily_summary(target_date)

        self.kpi_tx_label.config(text=str(summary["total_transactions"]))
        self.kpi_gross_label.config(text=f"${summary['gross_subtotal']:.2f}")
        self.kpi_disc_label.config(text=f"-${summary['total_discounts']:.2f}")
        self.kpi_net_label.config(text=f"${summary['net_revenue']:.2f}")

        # Actualizar gráficas matplotlib según periodo seleccionado
        period_val = PERIOD_FILTERS.get(self.period_var.get())
        if period_val == 0:
            analytics = self.reporting_service.get_analytics_charts_data(target_date=target_date)
        else:
            analytics = self.reporting_service.get_analytics_charts_data(days=period_val)
        self._render_charts(analytics)

        # Actualizar texto de corte diario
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

        if summary.get("total_surcharges", 0.0) > 0:
            lines.append(f"  * Recargos A Meses (+15%): ${summary['total_surcharges']:.2f}")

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

        # Actualizar tabla historial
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

    def _render_charts(self, analytics: dict) -> None:
        """Dibuja los 3 gráficos en matplotlib manejando estados vacíos sin errores."""
        self.figure.clear()
        axes = self.figure.subplots(1, 3)
        ax_rev, ax_top, ax_pay = axes

        for ax in axes:
            ax.set_facecolor(SURFACE_ALT)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color(BORDER_SUBTLE)
            ax.spines["bottom"].set_color(BORDER_SUBTLE)
            ax.tick_params(colors=TEXT_PRIMARY, labelsize=8)

        # 1. Ingresos en el tiempo (MXN)
        rev_data = analytics.get("revenue_over_time", [])
        ax_rev.set_title("Ingresos por Día (MXN)", fontsize=10, fontweight="bold", color=TEXT_PRIMARY, pad=10)
        if not rev_data or sum(d["revenue"] for d in rev_data) == 0:
            self._draw_empty_chart(ax_rev, "Sin ingresos registrados\nen este periodo")
        else:
            dates = [d["date"][5:] for d in rev_data]
            revs = [d["revenue"] for d in rev_data]
            bars = ax_rev.bar(dates, revs, color=PRIMARY, width=0.55, zorder=3)
            ax_rev.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
            ax_rev.set_ylabel("MXN ($)", fontsize=8, color=TEXT_MUTED)
            ax_rev.tick_params(axis="x", rotation=25)
            for bar, val in zip(bars, revs):
                ax_rev.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height(),
                    f"${val:,.0f}",
                    ha="center",
                    va="bottom",
                    fontsize=7.5,
                    color=TEXT_PRIMARY,
                )

        # 2. Productos más vendidos (por ingreso y unidades)
        top_data = analytics.get("top_products", [])
        ax_top.set_title("Top Productos Vendidos", fontsize=10, fontweight="bold", color=TEXT_PRIMARY, pad=10)
        if not top_data:
            self._draw_empty_chart(ax_top, "Sin productos vendidos\nen este periodo")
        else:
            names = [
                (p["product_name"][:18] + "…") if len(p["product_name"]) > 19 else p["product_name"]
                for p in reversed(top_data)
            ]
            revs = [p["total_revenue"] for p in reversed(top_data)]
            qtys = [p["total_qty"] for p in reversed(top_data)]
            bars = ax_top.barh(names, revs, color="#0EA5E9", height=0.55, zorder=3)
            ax_top.grid(axis="x", linestyle="--", alpha=0.4, zorder=0)
            ax_top.set_xlabel("Ingreso (MXN)", fontsize=8, color=TEXT_MUTED)
            for bar, val, qty in zip(bars, revs, qtys):
                qty_lbl = f"{qty:.0f}" if float(qty).is_integer() else f"{qty:.1f}"
                ax_top.text(
                    bar.get_width(),
                    bar.get_y() + bar.get_height() / 2,
                    f" ${val:,.0f} ({qty_lbl}u)",
                    ha="left",
                    va="center",
                    fontsize=7.5,
                    color=TEXT_PRIMARY,
                )
            ax_top.set_xlim(0, max(revs) * 1.32 if revs else 1)

        # 3. Distribución por Método de Pago
        pay_data = [p for p in analytics.get("payment_distribution", []) if p["total"] > 0]
        ax_pay.set_title("Métodos de Pago (MXN)", fontsize=10, fontweight="bold", color=TEXT_PRIMARY, pad=10)
        if not pay_data:
            self._draw_empty_chart(ax_pay, "Sin pagos registrados\nen este periodo")
        else:
            labels = [f"{p['label']}\n(${p['total']:,.0f})" for p in pay_data]
            values = [p["total"] for p in pay_data]
            palette = [PRIMARY, "#0EA5E9", "#8B5CF6", ACCENT_GOLD]
            ax_pay.pie(
                values,
                labels=labels,
                autopct="%1.0f%%",
                startangle=90,
                colors=palette[: len(values)],
                wedgeprops={"width": 0.52, "edgecolor": SURFACE},
                textprops={"fontsize": 8, "color": TEXT_PRIMARY},
            )

        self.figure.tight_layout(pad=2.0)
        self.canvas.draw_idle()

    @staticmethod
    def _draw_empty_chart(ax, message: str) -> None:
        ax.text(
            0.5,
            0.5,
            message,
            ha="center",
            va="center",
            fontsize=9.5,
            color=TEXT_MUTED,
            transform=ax.transAxes,
        )
        ax.set_xticks([])
        ax.set_yticks([])

    def _get_selected_receipt_payload(self):
        selected = self.sales_tree.selection()
        if not selected:
            messagebox.showinfo("Seleccionar Ticket", "Selecciona una venta del historial.", parent=self)
            return None, None
        receipt_no = selected[0]
        sale = self.sales_repo.get_sale_by_receipt(receipt_no)
        if not sale:
            messagebox.showerror("Error", f"No se encontró el ticket {receipt_no}.", parent=self)
            return None, None

        prod_repo = self.product_repo or ProductRepository(self.sales_repo.db_path)
        pos_service = POSService(prod_repo, self.sales_repo, None, None)  # type: ignore[arg-type]
        return sale, pos_service.format_receipt_text(sale)

    def _view_selected_receipt(self):
        sale, receipt_text = self._get_selected_receipt_payload()
        if not sale or receipt_text is None:
            return
        ReceiptModal(self.winfo_toplevel(), receipt_text, sale.receipt_number)

    def _download_selected_receipt(self):
        sale, receipt_text = self._get_selected_receipt_payload()
        if not sale or receipt_text is None:
            return
        try:
            download_receipt_dialog(self.winfo_toplevel(), receipt_text, sale.receipt_number)
        except Exception as e:
            messagebox.showerror("Error al Descargar", str(e), parent=self)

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
