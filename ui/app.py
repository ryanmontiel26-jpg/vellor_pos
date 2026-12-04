"""Ventana principal de Vellor POS con soporte HiDPI y navegación limpia por pestañas."""

import tkinter as tk
from tkinter import ttk

import config
from database.db_init import init_database
from repositories.product_repository import ProductRepository
from repositories.sales_repository import SalesRepository
from services.pricing_service import PricingService
from services.inventory_service import InventoryService
from services.pos_service import POSService
from services.reporting_service import ReportingService

from ui.theme import (
    BG_APP, BG_HEADER, BORDER_SUBTLE, FONT_BRAND, FONT_SMALL,
    FONT_SMALL_BOLD, SURFACE, TEXT_MUTED, WHITE,
    apply_custom_theme, enable_high_dpi,
)
from ui.pos_view import POSView
from ui.inventory_view import InventoryView
from ui.reports_view import ReportsView


class VellorApp(tk.Tk):
    def __init__(self):
        enable_high_dpi()
        super().__init__()
        self.title("Vellor POS • Punto de Venta e Inventario")
        self.geometry("1360x840")
        self.minsize(1120, 720)

        apply_custom_theme(self)
        self._center_on_screen()

        # Asegurar esquema/migraciones listas incluso si se inicia ui/app.py directo
        init_database(seed_sample_data=True)

        # Inicializar repositorios y servicios de dominio
        self.product_repo = ProductRepository()
        self.sales_repo = SalesRepository()
        self.pricing_service = PricingService(self.product_repo.get_discount_rules())
        self.inventory_service = InventoryService(self.product_repo)
        self.pos_service = POSService(
            self.product_repo,
            self.sales_repo,
            self.pricing_service,
            self.inventory_service,
        )
        self.reporting_service = ReportingService(self.sales_repo)

        self._build_ui()

    def _center_on_screen(self):
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(1360, int(sw * 0.9))
        h = min(840, int(sh * 0.88))
        x = (sw - w) // 2
        y = max(0, (sh - h) // 2 - 15)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _build_ui(self):
        # Barra superior elegante estilo boutique
        top_header = tk.Frame(self, bg=BG_HEADER, padx=20, pady=12)
        top_header.pack(fill="x")

        brand_box = tk.Frame(top_header, bg=BG_HEADER)
        brand_box.pack(side="left")
        tk.Label(
            brand_box,
            text="VELLOR POS",
            font=FONT_BRAND,
            bg=BG_HEADER,
            fg=WHITE,
        ).pack(side="left")
        tk.Label(
            brand_box,
            text="   |   Alta Perfumería • Decants (ml) • Calzado Exclusivo",
            font=FONT_SMALL,
            bg=BG_HEADER,
            fg="#94A3B8",
        ).pack(side="left", padx=(6, 0), pady=(2, 0))

        tk.Label(
            top_header,
            text="● SQLite Activo",
            font=FONT_SMALL_BOLD,
            bg=BG_HEADER,
            fg="#34D399",
        ).pack(side="right")

        # Contenedor principal de pestañas
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=0, pady=(4, 0))

        self.pos_tab = POSView(
            self.notebook,
            self.pos_service,
            self.inventory_service,
            on_sale_completed=self._on_sale_completed,
        )
        self.notebook.add(self.pos_tab, text="  Punto de Venta  ")

        self.inventory_tab = InventoryView(
            self.notebook,
            self.inventory_service,
        )
        self.notebook.add(self.inventory_tab, text="  Inventario y Altas  ")

        self.reports_tab = ReportsView(
            self.notebook,
            self.sales_repo,
            self.reporting_service,
        )
        self.notebook.add(self.reports_tab, text="  Corte Diario y Reportes  ")

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        # Barra de estado inferior limpia
        status_bar = tk.Frame(
            self,
            bg=SURFACE,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=18,
            pady=6,
        )
        status_bar.pack(side="bottom", fill="x")

        tk.Label(
            status_bar,
            text=f"Sucursal: {config.STORE_NAME}",
            font=FONT_SMALL,
            bg=SURFACE,
            fg=TEXT_MUTED,
        ).pack(side="left")

        tk.Label(
            status_bar,
            text=f"Base de Datos: {config.DATABASE_PATH.name}",
            font=FONT_SMALL,
            bg=SURFACE,
            fg=TEXT_MUTED,
        ).pack(side="left", padx=20)

        tk.Label(
            status_bar,
            text="Vellor POS v1.1 • Prototipo Funcional en Español",
            font=FONT_SMALL,
            bg=SURFACE,
            fg=TEXT_MUTED,
        ).pack(side="right")

    def _on_sale_completed(self):
        """Sincroniza pestañas de Inventario y Reportes al confirmar una venta."""
        self.inventory_tab.refresh_inventory()
        self.reports_tab.refresh_reports()

    def _on_tab_changed(self, event):
        """Actualiza automáticamente los datos de la pestaña visible."""
        selected_tab = self.notebook.tab(self.notebook.select(), "text").strip()
        if "Inventario" in selected_tab:
            self.inventory_tab.refresh_inventory()
        elif "Reportes" in selected_tab:
            self.reports_tab.refresh_reports()
        elif "Punto de Venta" in selected_tab:
            self.pos_tab.refresh_catalog()


if __name__ == "__main__":
    app = VellorApp()
    app.mainloop()
