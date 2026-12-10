"""Vista principal de Caja (POS): catálogo dinámico, variantes, carrito y cobro."""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable, Optional

import config
from models.product import Product, ProductType
from models.sale import PaymentMethod
from repositories.sales_repository import InsufficientStockError
from services.inventory_service import InventoryService
from services.pos_service import POSService
from ui.receipt_modal import ReceiptModal
from ui.theme import (
    ACCENT_GOLD, BG_APP, BORDER_SUBTLE, DANGER, DANGER_BG,
    FONT_BODY, FONT_BODY_BOLD, FONT_LARGE_TOTAL, FONT_SMALL,
    FONT_SMALL_BOLD, FONT_SUBTITLE, FONT_TITLE, PRIMARY,
    SUCCESS, SURFACE, SURFACE_ALT, TEXT_MUTED, TEXT_PRIMARY, WHITE,
    create_card, create_flat_button,
)

CATEGORY_LABEL_TO_ENUM = {
    "Todas las categorías": None,
    "Perfume Sellado": ProductType.FRAGRANCE_SEALED,
    "Decant (ml)": ProductType.FRAGRANCE_DECANT,
    "Calzado / Sneaker": ProductType.FOOTWEAR,
}

PAYMENT_OPTIONS = [
    ("Efectivo", PaymentMethod.CASH),
    ("Tarjeta", PaymentMethod.CARD),
    ("Transferencia", PaymentMethod.TRANSFER),
    ("A meses (+15%)", PaymentMethod.INSTALLMENTS),
]


class POSView(ttk.Frame):
    def __init__(
        self,
        parent: ttk.Notebook,
        pos_service: POSService,
        inventory_service: InventoryService,
        on_sale_completed: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent, padding=16)
        self.pos_service = pos_service
        self.inventory_service = inventory_service
        self.on_sale_completed = on_sale_completed

        self.selected_product: Optional[Product] = None
        self.products_cache: list[Product] = []
        self.selected_payment_method: PaymentMethod = PaymentMethod.CARD
        self.selected_months: int = 3
        self.payment_buttons: dict[PaymentMethod, tk.Button] = {}
        self.month_buttons: dict[int, tk.Button] = {}

        self._build_ui()
        self.refresh_catalog()
        self._refresh_cart_view()

    def _build_ui(self):
        # Grid responsivo 60% Catálogo / 40% Carrito y Cobro
        self.columnconfigure(0, weight=3, uniform="pos_cols")
        self.columnconfigure(1, weight=2, uniform="pos_cols")
        self.rowconfigure(0, weight=1)

        left_col = ttk.Frame(self)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        right_col = ttk.Frame(self)
        right_col.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        self._build_catalog_panel(left_col)
        self._build_cart_panel(right_col)

    def _build_catalog_panel(self, parent: ttk.Frame):
        """Panel izquierdo: tabla de productos primero, filtros (incl. familia olfativa) y variantes."""
        catalog_card = create_card(parent, padding=16)
        catalog_card.pack(fill="both", expand=True)
        body = catalog_card.body

        # 1. Encabezado de Productos primero
        top_row = tk.Frame(body, bg=SURFACE)
        top_row.pack(fill="x", pady=(0, 8))

        tk.Label(
            top_row,
            text="Productos (Catálogo)",
            font=FONT_TITLE,
            bg=SURFACE,
            fg=TEXT_PRIMARY,
        ).pack(side="left")

        create_flat_button(
            top_row,
            text="Actualizar",
            command=self.refresh_catalog,
            variant="secondary",
            padx=12,
            pady=5,
            font=FONT_SMALL_BOLD,
        ).pack(side="right")

        # Filtros compactos de Categoría, Familia Olfativa y Búsqueda
        filter_row = tk.Frame(body, bg=SURFACE)
        filter_row.pack(fill="x", pady=(0, 8))

        tk.Label(filter_row, text="Tipo:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.category_var = tk.StringVar(value="Todas las categorías")
        cat_combo = ttk.Combobox(
            filter_row,
            textvariable=self.category_var,
            values=list(CATEGORY_LABEL_TO_ENUM.keys()),
            state="readonly",
            width=18,
        )
        cat_combo.pack(side="left", padx=(0, 10))
        cat_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_catalog())

        tk.Label(filter_row, text="Familia Olfativa:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.olfactory_var = tk.StringVar(value="Todas")
        self.olfactory_combo = ttk.Combobox(
            filter_row,
            textvariable=self.olfactory_var,
            values=["Todas"] + config.OLFACTORY_FAMILIES,
            state="readonly",
            width=16,
        )
        self.olfactory_combo.pack(side="left", padx=(0, 10))
        self.olfactory_combo.bind("<<ComboboxSelected>>", lambda e: self._apply_search_filter())

        tk.Label(filter_row, text="Buscar:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *args: self._apply_search_filter())
        search_entry = ttk.Entry(filter_row, textvariable=self.search_var)
        search_entry.pack(side="left", fill="x", expand=True)

        # 2. Tabla de Productos (ocupa la parte superior/central principal)
        table_wrap = tk.Frame(body, bg=SURFACE, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        table_wrap.pack(fill="both", expand=True, pady=(0, 10))

        columns = ("sku", "brand", "name", "olfactory", "category", "price", "stock")
        self.catalog_tree = ttk.Treeview(
            table_wrap,
            columns=columns,
            show="headings",
            selectmode="browse",
        )
        self.catalog_tree.heading("sku", text="SKU")
        self.catalog_tree.heading("brand", text="Marca")
        self.catalog_tree.heading("name", text="Producto")
        self.catalog_tree.heading("olfactory", text="Familia Olfativa")
        self.catalog_tree.heading("category", text="Tipo")
        self.catalog_tree.heading("price", text="Precio")
        self.catalog_tree.heading("stock", text="Existencias")

        self.catalog_tree.column("sku", width=105, anchor="w")
        self.catalog_tree.column("brand", width=115, anchor="w")
        self.catalog_tree.column("name", width=165, anchor="w")
        self.catalog_tree.column("olfactory", width=120, anchor="center")
        self.catalog_tree.column("category", width=110, anchor="center")
        self.catalog_tree.column("price", width=75, anchor="e")
        self.catalog_tree.column("stock", width=165, anchor="w")

        self.catalog_tree.tag_configure("even", background=SURFACE)
        self.catalog_tree.tag_configure("odd", background=SURFACE_ALT)
        self.catalog_tree.tag_configure("low", background=DANGER_BG, foreground=DANGER)

        scroll_y = ttk.Scrollbar(table_wrap, orient="vertical", command=self.catalog_tree.yview)
        self.catalog_tree.configure(yscrollcommand=scroll_y.set)
        self.catalog_tree.pack(side="left", fill="both", expand=True)
        scroll_y.pack(side="right", fill="y")

        self.catalog_tree.bind("<<TreeviewSelect>>", self._on_product_selected)

        # 3. Tarjeta secundaria inferior de selección de variante y cantidad
        action_box = tk.Frame(
            body,
            bg=SURFACE_ALT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        action_box.pack(fill="x")

        self.selected_item_label = tk.Label(
            action_box,
            text="Selecciona un artículo del catálogo para configurar cantidad o talla",
            font=FONT_BODY_BOLD,
            bg=SURFACE_ALT,
            fg=TEXT_PRIMARY,
            anchor="w",
        )
        self.selected_item_label.pack(fill="x", pady=(0, 8))

        controls_row = tk.Frame(action_box, bg=SURFACE_ALT)
        controls_row.pack(fill="x")

        self.dynamic_controls_frame = tk.Frame(controls_row, bg=SURFACE_ALT)
        self.dynamic_controls_frame.pack(side="left", fill="x", expand=True)

        self.add_btn = create_flat_button(
            controls_row,
            text="+ Agregar al Carrito",
            command=self._add_selected_to_cart,
            variant="primary",
            padx=18,
            pady=8,
        )
        self.add_btn.config(state="disabled")
        self.add_btn.pack(side="right", padx=(10, 0))

    def _build_cart_panel(self, parent: ttk.Frame):
        """Panel derecho: carrito en vivo, promociones, método de pago y totales."""
        cart_card = create_card(parent, padding=16)
        cart_card.pack(fill="both", expand=True)
        body = cart_card.body

        # Cabecera del carrito (arriba)
        cart_header = tk.Frame(body, bg=SURFACE)
        cart_header.pack(side="top", fill="x", pady=(0, 8))

        tk.Label(cart_header, text="Carrito de Venta", font=FONT_TITLE, bg=SURFACE, fg=TEXT_PRIMARY).pack(side="left")

        btn_bar = tk.Frame(cart_header, bg=SURFACE)
        btn_bar.pack(side="right")
        create_flat_button(
            btn_bar, text="Quitar", command=self._remove_cart_item, variant="secondary", padx=10, pady=4, font=FONT_SMALL_BOLD
        ).pack(side="left", padx=(0, 6))
        create_flat_button(
            btn_bar, text="Vaciar", command=self._clear_cart, variant="danger", padx=10, pady=4, font=FONT_SMALL_BOLD
        ).pack(side="left")

        # Botón Principal de Cobro (anclado abajo para nunca recortarse en HiDPI)
        self.checkout_btn = create_flat_button(
            body,
            text="Confirmar Venta y Generar Ticket",
            command=self._confirm_sale,
            variant="primary",
            pady=10,
            font=FONT_SUBTITLE,
        )
        self.checkout_btn.pack(side="bottom", fill="x")

        # Resumen de Totales (anclado sobre el botón de cobro)
        totals_card = tk.Frame(
            body,
            bg=SURFACE_ALT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        totals_card.pack(side="bottom", fill="x", pady=(0, 8))

        row_sub = tk.Frame(totals_card, bg=SURFACE_ALT)
        row_sub.pack(fill="x")
        tk.Label(row_sub, text="Subtotal:", font=FONT_BODY, bg=SURFACE_ALT, fg=TEXT_MUTED).pack(side="left")
        self.subtotal_label = tk.Label(row_sub, text="$0.00", font=FONT_BODY_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY)
        self.subtotal_label.pack(side="right")

        row_disc = tk.Frame(totals_card, bg=SURFACE_ALT)
        row_disc.pack(fill="x", pady=(2, 2))
        tk.Label(row_disc, text="Descuentos:", font=FONT_BODY, bg=SURFACE_ALT, fg=TEXT_MUTED).pack(side="left")
        self.discount_label = tk.Label(row_disc, text="-$0.00", font=FONT_BODY_BOLD, bg=SURFACE_ALT, fg=ACCENT_GOLD)
        self.discount_label.pack(side="right")

        self.surcharge_row = tk.Frame(totals_card, bg=SURFACE_ALT)
        tk.Label(self.surcharge_row, text="Recargo a meses (+15%):", font=FONT_BODY, bg=SURFACE_ALT, fg=TEXT_MUTED).pack(side="left")
        self.surcharge_label = tk.Label(self.surcharge_row, text="+$0.00", font=FONT_BODY_BOLD, bg=SURFACE_ALT, fg=DANGER)
        self.surcharge_label.pack(side="right")

        self.totals_sep = tk.Frame(totals_card, bg=BORDER_SUBTLE, height=1)
        self.totals_sep.pack(fill="x", pady=4)

        row_tot = tk.Frame(totals_card, bg=SURFACE_ALT)
        row_tot.pack(fill="x")
        tk.Label(row_tot, text="TOTAL A PAGAR (MXN):", font=FONT_SUBTITLE, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left", pady=2)
        self.final_label = tk.Label(row_tot, text="$0.00", font=FONT_LARGE_TOTAL, bg=SURFACE_ALT, fg=PRIMARY)
        self.final_label.pack(side="right")

        # Método de Pago, A Meses y Notas
        pay_box = tk.Frame(body, bg=SURFACE)
        pay_box.pack(side="bottom", fill="x", pady=(0, 8))

        tk.Label(pay_box, text="Método de Pago:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_PRIMARY).pack(anchor="w", pady=(0, 4))
        pay_pills = tk.Frame(pay_box, bg=SURFACE)
        pay_pills.pack(fill="x", pady=(0, 3))

        for idx, (label, method) in enumerate(PAYMENT_OPTIONS):
            btn = tk.Button(
                pay_pills,
                text=label,
                command=lambda m=method: self._select_payment_method(m),
                font=FONT_SMALL_BOLD,
                relief="flat",
                bd=0,
                padx=8,
                pady=6,
                cursor="hand2",
                highlightthickness=1,
                highlightbackground=BORDER_SUBTLE,
            )
            btn.pack(side="left", fill="x", expand=True, padx=(0 if idx == 0 else 4, 0))
            self.payment_buttons[method] = btn

        self.installment_hint_label = tk.Label(
            pay_box,
            text=f"A meses: disponible en compras mayores a ${config.INSTALLMENT_MIN_AMOUNT_MXN:.2f} MXN",
            font=FONT_SMALL,
            bg=SURFACE,
            fg=TEXT_MUTED,
            anchor="w",
        )
        self.installment_hint_label.pack(fill="x", pady=(2, 2))

        # Selector de Plazo (1, 2 o 3 meses) - visible cuando "A meses" está activo
        self.installment_frame = tk.Frame(
            pay_box,
            bg=SURFACE_ALT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=10,
            pady=6,
        )
        months_row = tk.Frame(self.installment_frame, bg=SURFACE_ALT)
        months_row.pack(fill="x")
        tk.Label(months_row, text="Plazo:", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left", padx=(0, 8))

        for m in range(1, config.INSTALLMENT_MAX_MONTHS + 1):
            m_label = f"{m} mes" if m == 1 else f"{m} meses"
            m_btn = tk.Button(
                months_row,
                text=m_label,
                command=lambda months=m: self._select_months(months),
                font=FONT_SMALL_BOLD,
                relief="flat",
                bd=0,
                padx=10,
                pady=4,
                cursor="hand2",
                highlightthickness=1,
                highlightbackground=BORDER_SUBTLE,
            )
            m_btn.pack(side="left", padx=(0, 6))
            self.month_buttons[m] = m_btn

        self.monthly_preview_label = tk.Label(
            months_row,
            text="",
            font=FONT_SMALL_BOLD,
            bg=SURFACE_ALT,
            fg=PRIMARY,
        )
        self.monthly_preview_label.pack(side="right")

        self.notes_row = tk.Frame(pay_box, bg=SURFACE)
        self.notes_row.pack(fill="x", pady=(4, 0))
        tk.Label(self.notes_row, text="Notas / Cliente:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_PRIMARY).pack(side="left", padx=(0, 8))
        self.notes_var = tk.StringVar()
        ttk.Entry(self.notes_row, textvariable=self.notes_var).pack(side="left", fill="x", expand=True)

        # Sección Código Promocional
        promo_box = tk.Frame(
            body,
            bg=SURFACE_ALT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        promo_box.pack(side="bottom", fill="x", pady=(0, 8))

        promo_row = tk.Frame(promo_box, bg=SURFACE_ALT)
        promo_row.pack(fill="x")
        tk.Label(promo_row, text="Cupón:", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left", padx=(0, 6))
        self.promo_var = tk.StringVar()
        ttk.Entry(promo_row, textvariable=self.promo_var, width=16).pack(side="left", padx=(0, 8))
        create_flat_button(
            promo_row, text="Aplicar", command=self._apply_promo, variant="secondary", padx=12, pady=4, font=FONT_SMALL_BOLD
        ).pack(side="left", padx=(0, 4))
        create_flat_button(
            promo_row, text="Quitar", command=self._remove_promo, variant="secondary", padx=10, pady=4, font=FONT_SMALL
        ).pack(side="left")

        self.promo_feedback_label = tk.Label(
            promo_box,
            text="Disponibles: VELLOR10 (10%) • WELCOME20 ($20)",
            font=FONT_SMALL,
            bg=SURFACE_ALT,
            fg=TEXT_MUTED,
            anchor="w",
        )
        self.promo_feedback_label.pack(fill="x", pady=(4, 0))

        # Tabla del Carrito (ocupa todo el espacio restante flexible)
        cart_wrap = tk.Frame(body, bg=SURFACE, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        cart_wrap.pack(side="top", fill="both", expand=True, pady=(0, 8))

        cart_cols = ("item", "variant", "qty", "price", "disc", "total")
        self.cart_tree = ttk.Treeview(
            cart_wrap,
            columns=cart_cols,
            show="headings",
            selectmode="browse",
            height=4,
        )
        self.cart_tree.heading("item", text="Artículo")
        self.cart_tree.heading("variant", text="Detalle")
        self.cart_tree.heading("qty", text="Cant.")
        self.cart_tree.heading("price", text="Unit.")
        self.cart_tree.heading("disc", text="Desc.")
        self.cart_tree.heading("total", text="Importe")

        self.cart_tree.column("item", width=135, anchor="w")
        self.cart_tree.column("variant", width=100, anchor="center")
        self.cart_tree.column("qty", width=55, anchor="center")
        self.cart_tree.column("price", width=65, anchor="e")
        self.cart_tree.column("disc", width=65, anchor="e")
        self.cart_tree.column("total", width=75, anchor="e")

        c_scroll = ttk.Scrollbar(cart_wrap, orient="vertical", command=self.cart_tree.yview)
        self.cart_tree.configure(yscrollcommand=c_scroll.set)
        self.cart_tree.pack(side="left", fill="both", expand=True)
        c_scroll.pack(side="right", fill="y")

    def refresh_catalog(self):
        """Recarga el catálogo de productos desde SQLite y actualiza familias olfativas."""
        cat_label = self.category_var.get()
        filter_enum = CATEGORY_LABEL_TO_ENUM.get(cat_label)
        self.products_cache = self.inventory_service.get_catalog(filter_enum)

        # Incluir familias olfativas personalizadas existentes en el filtro
        all_families = list(config.OLFACTORY_FAMILIES)
        for p in self.products_cache:
            if p.olfactory_family and p.olfactory_family not in all_families:
                all_families.append(p.olfactory_family)
        self.olfactory_combo["values"] = ["Todas"] + all_families

        # Si hay un producto seleccionado en pantalla, recargar su precio/stock actualizado
        if self.selected_product is not None:
            latest = self.inventory_service.get_product(self.selected_product.id)
            if latest:
                self.selected_product = latest
                fam_badge = (
                    f" • Familia: {latest.olfactory_family}"
                    if latest.olfactory_family and latest.olfactory_family != "N/A"
                    else ""
                )
                self.selected_item_label.config(
                    text=f"{latest.brand} — {latest.name} ({latest.formatted_price}){fam_badge}",
                    fg=PRIMARY,
                )

        self._apply_search_filter()

    def _apply_search_filter(self):
        """Filtra la tabla de catálogo en tiempo real por texto y familia olfativa."""
        query = self.search_var.get().strip().lower()
        olfactory_filter = self.olfactory_var.get()

        filtered = self.products_cache
        if olfactory_filter and olfactory_filter != "Todas":
            filtered = [p for p in filtered if p.olfactory_family.lower() == olfactory_filter.lower()]

        if query:
            filtered = [
                p for p in filtered
                if query in p.name.lower()
                or query in p.brand.lower()
                or query in p.sku.lower()
                or query in p.olfactory_family.lower()
            ]
        self._populate_catalog_tree(filtered)

    def _populate_catalog_tree(self, products: list[Product]):
        self.catalog_tree.delete(*self.catalog_tree.get_children())
        for idx, p in enumerate(products):
            tag = "low" if p.is_low_stock() else ("even" if idx % 2 == 0 else "odd")
            self.catalog_tree.insert(
                "",
                "end",
                iid=str(p.id),
                tags=(tag,),
                values=(
                    p.sku,
                    p.brand,
                    p.name,
                    p.olfactory_family,
                    p.category.display_name,
                    p.formatted_price,
                    p.stock_summary,
                ),
            )

    def _on_product_selected(self, event):
        """Construye controles dinámicos según el tipo de producto seleccionado."""
        selected_ids = self.catalog_tree.selection()
        if not selected_ids:
            return

        product_id = int(selected_ids[0])
        self.selected_product = self.inventory_service.get_product(product_id)
        if not self.selected_product:
            return

        for widget in self.dynamic_controls_frame.winfo_children():
            widget.destroy()

        fam_badge = (
            f" • Familia: {self.selected_product.olfactory_family}"
            if self.selected_product.olfactory_family and self.selected_product.olfactory_family != "N/A"
            else ""
        )
        self.selected_item_label.config(
            text=f"{self.selected_product.brand} — {self.selected_product.name} ({self.selected_product.formatted_price}){fam_badge}",
            fg=PRIMARY,
        )
        self.add_btn.config(state="normal")

        if self.selected_product.category == ProductType.FOOTWEAR:
            tk.Label(self.dynamic_controls_frame, text="Talla:", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left", padx=(0, 6))

            size_options = [
                f"{s.size} ({s.stock} disp.)"
                for s in self.selected_product.sizes if s.stock > 0
            ]
            self.size_select_var = tk.StringVar()
            if size_options:
                self.size_select_var.set(size_options[0])
            ttk.Combobox(
                self.dynamic_controls_frame,
                textvariable=self.size_select_var,
                values=size_options,
                state="readonly",
                width=18,
            ).pack(side="left", padx=(0, 12))

            tk.Label(self.dynamic_controls_frame, text="Pares:", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left", padx=(0, 6))
            self.qty_var = tk.StringVar(value="1")
            ttk.Spinbox(self.dynamic_controls_frame, from_=1, to=10, textvariable=self.qty_var, width=5).pack(side="left")

        elif self.selected_product.category == ProductType.FRAGRANCE_DECANT:
            tk.Label(
                self.dynamic_controls_frame,
                text=f"Mililitros ({self.selected_product.stock_ml:.1f} ml disp.):",
                font=FONT_SMALL_BOLD,
                bg=SURFACE_ALT,
                fg=TEXT_PRIMARY,
            ).pack(side="left", padx=(0, 8))

            self.decant_ml_var = tk.StringVar(value="10.0")
            for ml in (5, 10, 20):
                create_flat_button(
                    self.dynamic_controls_frame,
                    text=f"{ml} ml",
                    command=lambda m=ml: self.decant_ml_var.set(f"{float(m):.1f}"),
                    variant="secondary",
                    padx=8,
                    pady=4,
                    font=FONT_SMALL_BOLD,
                ).pack(side="left", padx=2)

            tk.Label(self.dynamic_controls_frame, text="Otro:", font=FONT_SMALL, bg=SURFACE_ALT, fg=TEXT_MUTED).pack(side="left", padx=(8, 4))
            ttk.Spinbox(
                self.dynamic_controls_frame,
                from_=1.0,
                to=100.0,
                increment=1.0,
                textvariable=self.decant_ml_var,
                width=6,
            ).pack(side="left")

        elif self.selected_product.category == ProductType.FRAGRANCE_SEALED:
            tk.Label(
                self.dynamic_controls_frame,
                text=f"Botellas ({self.selected_product.stock_units} disp.):",
                font=FONT_SMALL_BOLD,
                bg=SURFACE_ALT,
                fg=TEXT_PRIMARY,
            ).pack(side="left", padx=(0, 8))
            self.qty_var = tk.StringVar(value="1")
            ttk.Spinbox(
                self.dynamic_controls_frame,
                from_=1,
                to=max(1, self.selected_product.stock_units),
                textvariable=self.qty_var,
                width=6,
            ).pack(side="left")

    def _add_selected_to_cart(self):
        """Valida e inserta el producto configurado en el carrito actual."""
        if not self.selected_product:
            return

        selected_size = None
        quantity = 1.0

        if self.selected_product.category == ProductType.FOOTWEAR:
            raw_size = self.size_select_var.get()
            if not raw_size:
                messagebox.showwarning("Talla Requerida", "Este calzado no tiene tallas disponibles.", parent=self)
                return
            selected_size = raw_size.split(" (")[0]
            try:
                quantity = float(self.qty_var.get())
            except ValueError:
                messagebox.showwarning("Dato Inválido", "Ingresa una cantidad válida de pares.", parent=self)
                return

        elif self.selected_product.category == ProductType.FRAGRANCE_DECANT:
            try:
                quantity = float(self.decant_ml_var.get())
            except ValueError:
                messagebox.showwarning("Dato Inválido", "Ingresa una cantidad válida de mililitros.", parent=self)
                return

        elif self.selected_product.category == ProductType.FRAGRANCE_SEALED:
            try:
                quantity = float(self.qty_var.get())
            except ValueError:
                messagebox.showwarning("Dato Inválido", "Ingresa una cantidad válida de botellas.", parent=self)
                return

        ok, msg = self.pos_service.add_to_cart(
            self.selected_product,
            quantity=quantity,
            selected_size=selected_size,
        )

        if not ok:
            messagebox.showwarning("Stock Insuficiente", msg, parent=self)
            return

        self._refresh_cart_view()

    def _select_payment_method(self, method: PaymentMethod):
        """Selecciona el método de pago verificando elegibilidad para pagos a meses."""
        if method == PaymentMethod.INSTALLMENTS and not self.pos_service.is_installments_eligible():
            messagebox.showwarning(
                "Monto Mínimo Requerido",
                f"El pago a meses solo se habilita en compras mayores a ${config.INSTALLMENT_MIN_AMOUNT_MXN:.2f} MXN.",
                parent=self,
            )
            return
        self.selected_payment_method = method
        self._update_payment_ui()

    def _select_months(self, months: int):
        """Selecciona el plazo en meses (1, 2 o 3)."""
        self.selected_months = months
        self._update_payment_ui()

    def _update_payment_ui(self):
        """Sincroniza botones de pago, disponibilidad > $500 MXN, recargo +15% y totales."""
        base_breakdown = self.pos_service.get_payment_breakdown(PaymentMethod.CARD)
        eligible = base_breakdown["installments_eligible"]

        # Si el carrito bajó de $500 MXN mientras estaba en "A meses", volver a Tarjeta automáticamente
        if not eligible and self.selected_payment_method == PaymentMethod.INSTALLMENTS:
            self.selected_payment_method = PaymentMethod.CARD

        # Estilos visuales de botones de método de pago
        for method, btn in self.payment_buttons.items():
            if method == PaymentMethod.INSTALLMENTS and not eligible:
                btn.config(
                    state="disabled",
                    bg="#E2E8F0",
                    fg="#94A3B8",
                    cursor="arrow",
                )
            elif method == self.selected_payment_method:
                btn.config(
                    state="normal",
                    bg=PRIMARY,
                    fg=WHITE,
                    activebackground=PRIMARY,
                    activeforeground=WHITE,
                    cursor="hand2",
                )
            else:
                btn.config(
                    state="normal",
                    bg=SURFACE_ALT,
                    fg=TEXT_PRIMARY,
                    activebackground=BORDER_SUBTLE,
                    activeforeground=TEXT_PRIMARY,
                    cursor="hand2",
                )

        # Mensaje de elegibilidad (> $500 MXN)
        if eligible:
            self.installment_hint_label.config(
                text=f"Elegible para pago a meses (máx. {config.INSTALLMENT_MAX_MONTHS} meses, +15% de recargo).",
                fg=SUCCESS,
            )
        else:
            missing = max(0.0, round(config.INSTALLMENT_MIN_AMOUNT_MXN - base_breakdown["base_total"], 2))
            if base_breakdown["base_total"] > 0:
                msg = f"A meses deshabilitado: requiere compra > ${config.INSTALLMENT_MIN_AMOUNT_MXN:.2f} MXN (faltan ${missing:.2f}+)."
            else:
                msg = f"A meses disponible únicamente en compras mayores a ${config.INSTALLMENT_MIN_AMOUNT_MXN:.2f} MXN."
            self.installment_hint_label.config(text=msg, fg=TEXT_MUTED)

        # Mostrar u ocultar selector de plazo y fila de recargo +15%
        breakdown = self.pos_service.get_payment_breakdown(
            self.selected_payment_method,
            self.selected_months if self.selected_payment_method == PaymentMethod.INSTALLMENTS else None,
        )

        if self.selected_payment_method == PaymentMethod.INSTALLMENTS and eligible:
            if self.installment_frame.winfo_manager() != "pack":
                self.installment_frame.pack(fill="x", pady=(2, 4), before=self.notes_row)
            for m, m_btn in self.month_buttons.items():
                if m == self.selected_months:
                    m_btn.config(bg=PRIMARY, fg=WHITE, activebackground=PRIMARY, activeforeground=WHITE)
                else:
                    m_btn.config(bg=SURFACE, fg=TEXT_PRIMARY, activebackground=BORDER_SUBTLE, activeforeground=TEXT_PRIMARY)

            self.monthly_preview_label.config(
                text=f"{self.selected_months} pago{'s' if self.selected_months > 1 else ''} de ${breakdown['monthly_payment']:.2f} MXN"
            )
            if self.surcharge_row.winfo_manager() != "pack":
                self.surcharge_row.pack(fill="x", pady=(0, 2), before=self.totals_sep)
            self.surcharge_label.config(text=f"+${breakdown['surcharge_total']:.2f}")
        else:
            if self.installment_frame.winfo_manager() == "pack":
                self.installment_frame.pack_forget()
            if self.surcharge_row.winfo_manager() == "pack":
                self.surcharge_row.pack_forget()

        self.subtotal_label.config(text=f"${breakdown['subtotal']:.2f}")
        self.discount_label.config(text=f"-${breakdown['discount_total']:.2f}")
        self.final_label.config(text=f"${breakdown['final_total']:.2f}")

    def _refresh_cart_view(self):
        """Actualiza la tabla del carrito y recalcula los totales y opciones de pago."""
        self.cart_tree.delete(*self.cart_tree.get_children())
        for i, item in enumerate(self.pos_service.cart):
            qty_label = f"{item.quantity:.1f} ml" if item.product.category == ProductType.FRAGRANCE_DECANT else f"{int(item.quantity)}"
            disc_label = f"-${item.line_discount:.2f}" if item.line_discount > 0 else "$0.00"
            self.cart_tree.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    item.product.name,
                    item.variant_info,
                    qty_label,
                    f"${item.unit_price:.2f}",
                    disc_label,
                    f"${item.line_total:.2f}",
                ),
            )

        self._update_payment_ui()

    def _remove_cart_item(self):
        selected = self.cart_tree.selection()
        if not selected:
            return
        self.pos_service.remove_from_cart(int(selected[0]))
        self._refresh_cart_view()

    def _clear_cart(self):
        self.pos_service.clear_cart()
        self.promo_feedback_label.config(text="Disponibles: VELLOR10 (10%) • WELCOME20 ($20)", fg=TEXT_MUTED)
        self._refresh_cart_view()

    def _apply_promo(self):
        code = self.promo_var.get().strip()
        if not code:
            return
        ok, msg = self.pos_service.apply_promo_code(code)
        self.promo_feedback_label.config(text=msg, fg=SUCCESS if ok else DANGER)
        self._refresh_cart_view()

    def _remove_promo(self):
        self.promo_var.set("")
        self.pos_service.remove_promo_code()
        self.promo_feedback_label.config(text="Cupón retirado.", fg=TEXT_MUTED)
        self._refresh_cart_view()

    def _confirm_sale(self):
        """Valida carrito, procesa venta atómica en SQLite y abre el ticket."""
        if not self.pos_service.cart:
            messagebox.showwarning("Carrito Vacío", "Agrega al menos un artículo antes de confirmar la venta.", parent=self)
            return

        method = self.selected_payment_method
        months = self.selected_months if method == PaymentMethod.INSTALLMENTS else None
        notes = self.notes_var.get().strip() or None

        try:
            sale = self.pos_service.checkout(
                payment_method=method,
                notes=notes,
                installment_months=months,
            )
            self.selected_payment_method = PaymentMethod.CARD
            self._refresh_cart_view()
            self.refresh_catalog()
            self.promo_var.set("")
            self.notes_var.set("")
            self.promo_feedback_label.config(text="Disponibles: VELLOR10 (10%) • WELCOME20 ($20)", fg=TEXT_MUTED)

            if self.on_sale_completed:
                self.on_sale_completed()

            receipt_text = self.pos_service.format_receipt_text(sale)
            ReceiptModal(self.winfo_toplevel(), receipt_text, sale.receipt_number)

        except InsufficientStockError as e:
            messagebox.showerror("Venta Rechazada (Rollback Automático)", str(e), parent=self)
            self.refresh_catalog()
        except Exception as e:
            messagebox.showerror("Error al Cobrar", str(e), parent=self)
