"""Vista de Inventario y Altas: productos primero, familia olfativa, alta y reabastecimiento."""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable, Optional

import config
from models.product import Product, ProductType
from services.inventory_service import InventoryService
from ui.theme import (
    BORDER_SUBTLE, DANGER, DANGER_BG, FONT_BODY, FONT_BODY_BOLD,
    FONT_SMALL, FONT_SMALL_BOLD, FONT_SUBTITLE, FONT_TITLE,
    PRIMARY, SUCCESS, SUCCESS_BG, SURFACE, SURFACE_ALT,
    TEXT_MUTED, TEXT_PRIMARY, create_card, create_flat_button,
)

INV_CATEGORY_MAP = {
    "Todos": "ALL",
    "Perfume Sellado": "FRAGRANCE_SEALED",
    "Decant (ml)": "FRAGRANCE_DECANT",
    "Calzado / Sneaker": "FOOTWEAR",
    "Solo Stock Bajo": "LOW_STOCK_ONLY",
}

PRODUCT_CAT_LABELS = {
    "Perfume Sellado": ProductType.FRAGRANCE_SEALED,
    "Decant (ml)": ProductType.FRAGRANCE_DECANT,
    "Calzado / Sneaker": ProductType.FOOTWEAR,
}


class ProductFormPanel(tk.Frame):
    """Formulario reutilizable de Alta de Producto con Familia Olfativa y botón Guardar visible."""

    def __init__(
        self,
        parent: tk.Misc,
        inventory_service: InventoryService,
        on_saved: Callable[[str], None],
        bg: str = SURFACE_ALT,
        on_cancel: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent, bg=bg)
        self.inventory_service = inventory_service
        self.on_saved = on_saved
        self.on_cancel = on_cancel
        self.bg_color = bg

        self.sku_var = tk.StringVar()
        self.brand_var = tk.StringVar()
        self.name_var = tk.StringVar()
        self.cat_var = tk.StringVar(value="Perfume Sellado")
        self.olfactory_var = tk.StringVar(value="Amaderada")
        self.price_var = tk.StringVar()
        self.stock_var = tk.StringVar(value="5")
        self.cap_var = tk.StringVar(value="100")
        self.sizes_var = tk.StringVar(value="US 9.0:2, US 9.5:2, US 10.0:2")

        self._build_ui()

    def _build_ui(self):
        # Anclar botones abajo primero para garantizar visibilidad en HiDPI
        btn_row = tk.Frame(self, bg=self.bg_color)
        btn_row.pack(side="bottom", fill="x", pady=(10, 0))

        self.feedback_label = tk.Label(
            btn_row,
            text="",
            font=FONT_SMALL_BOLD,
            bg=self.bg_color,
            fg=SUCCESS,
            anchor="w",
        )
        self.feedback_label.pack(side="left", fill="x", expand=True)

        if self.on_cancel is not None:
            create_flat_button(
                btn_row, "Cancelar", self.on_cancel, variant="secondary", padx=14, pady=6
            ).pack(side="right", padx=(8, 0))

        create_flat_button(
            btn_row, "Limpiar", self.reset_form, variant="secondary", padx=12, pady=6
        ).pack(side="right", padx=(8, 0))

        self.save_btn = create_flat_button(
            btn_row,
            "Guardar Producto",
            self.save_product,
            variant="primary",
            padx=18,
            pady=7,
        )
        self.save_btn.pack(side="right")

        # Cuadrícula de campos de 2 columnas (más compacta y legible)
        grid = tk.Frame(self, bg=self.bg_color)
        grid.pack(side="top", fill="x")
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(3, weight=1)

        # Fila 0: SKU | Marca
        self._label(grid, "Código SKU *:", 0, 0)
        ttk.Entry(grid, textvariable=self.sku_var).grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=4)

        self._label(grid, "Marca *:", 0, 2)
        ttk.Entry(grid, textvariable=self.brand_var).grid(row=0, column=3, sticky="ew", pady=4)

        # Fila 1: Nombre | Categoría
        self._label(grid, "Nombre del Producto *:", 1, 0)
        ttk.Entry(grid, textvariable=self.name_var).grid(row=1, column=1, sticky="ew", padx=(0, 14), pady=4)

        self._label(grid, "Categoría *:", 1, 2)
        cat_combo = ttk.Combobox(
            grid,
            textvariable=self.cat_var,
            values=list(PRODUCT_CAT_LABELS.keys()),
            state="readonly",
        )
        cat_combo.grid(row=1, column=3, sticky="ew", pady=4)
        cat_combo.bind("<<ComboboxSelected>>", lambda e: self._on_category_changed())

        # Fila 2: Familia Olfativa | Precio Unitario
        self._label(grid, "Familia Olfativa:", 2, 0)
        self.olfactory_combo = ttk.Combobox(
            grid,
            textvariable=self.olfactory_var,
            values=config.OLFACTORY_FAMILIES,
        )
        self.olfactory_combo.grid(row=2, column=1, sticky="ew", padx=(0, 14), pady=4)

        self._label(grid, "Precio ($ / $/ml) *:", 2, 2)
        ttk.Entry(grid, textvariable=self.price_var).grid(row=2, column=3, sticky="ew", pady=4)

        # Fila 3: Controles dinámicos por categoría
        self.dynamic_frame = tk.Frame(self, bg=self.bg_color)
        self.dynamic_frame.pack(side="top", fill="x", pady=(6, 0))
        self._toggle_category_fields()

    def _label(self, parent: tk.Frame, text: str, row: int, col: int):
        tk.Label(
            parent,
            text=text,
            font=FONT_SMALL_BOLD,
            bg=self.bg_color,
            fg=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=row, column=col, sticky="w", padx=(0, 8), pady=4)

    def _on_category_changed(self):
        if self.cat_var.get() == "Calzado / Sneaker":
            self.olfactory_var.set("N/A")
        elif self.olfactory_var.get() == "N/A":
            self.olfactory_var.set("Amaderada")
        self._toggle_category_fields()

    def _toggle_category_fields(self):
        for w in self.dynamic_frame.winfo_children():
            w.destroy()

        self.dynamic_frame.columnconfigure(1, weight=1)
        self.dynamic_frame.columnconfigure(3, weight=1)

        cat = self.cat_var.get()
        if cat == "Perfume Sellado":
            self._label(self.dynamic_frame, "Botellas iniciales:", 0, 0)
            ttk.Entry(self.dynamic_frame, textvariable=self.stock_var).grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=4)
            self._label(self.dynamic_frame, "Capacidad (ml):", 0, 2)
            ttk.Entry(self.dynamic_frame, textvariable=self.cap_var).grid(row=0, column=3, sticky="ew", pady=4)
        elif cat == "Decant (ml)":
            self._label(self.dynamic_frame, "Mililitros iniciales:", 0, 0)
            ttk.Entry(self.dynamic_frame, textvariable=self.stock_var).grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=4)
            self._label(self.dynamic_frame, "Capacidad botella (ml):", 0, 2)
            ttk.Entry(self.dynamic_frame, textvariable=self.cap_var).grid(row=0, column=3, sticky="ew", pady=4)
        elif cat == "Calzado / Sneaker":
            self._label(self.dynamic_frame, "Tallas (Talla:Cant):", 0, 0)
            ttk.Entry(self.dynamic_frame, textvariable=self.sizes_var).grid(row=0, column=1, columnspan=3, sticky="ew", pady=4)
            tk.Label(
                self.dynamic_frame,
                text="Formato: US 8.5:1, US 9.0:3, US 10.0:2",
                font=FONT_SMALL,
                bg=self.bg_color,
                fg=TEXT_MUTED,
            ).grid(row=1, column=1, columnspan=3, sticky="w")

    def reset_form(self):
        """Limpia los campos del formulario tras guardar o cancelar."""
        self.sku_var.set("")
        self.brand_var.set("")
        self.name_var.set("")
        self.price_var.set("")
        if self.cat_var.get() == "Calzado / Sneaker":
            self.olfactory_var.set("N/A")
            self.sizes_var.set("US 9.0:2, US 9.5:2, US 10.0:2")
        else:
            self.olfactory_var.set("Amaderada")
            self.stock_var.set("5" if self.cat_var.get() == "Perfume Sellado" else "50")
            self.cap_var.set("100")

    def save_product(self) -> bool:
        """Valida los campos y registra el producto en inventario."""
        cat_enum = PRODUCT_CAT_LABELS[self.cat_var.get()]
        sku = self.sku_var.get().strip()
        name = self.name_var.get().strip()
        brand = self.brand_var.get().strip()
        olfactory = self.olfactory_var.get().strip() or "N/A"

        try:
            if not sku or not name or not brand:
                raise ValueError("Debes completar SKU, Marca y Nombre del Producto.")

            raw_price = self.price_var.get().strip()
            if not raw_price:
                raise ValueError("Debes ingresar el Precio Unitario.")
            price = float(raw_price)

            stock_units = 0
            stock_ml = 0.0
            cap_ml = None
            sizes = None

            if cat_enum == ProductType.FRAGRANCE_SEALED:
                stock_units = int(float(self.stock_var.get().strip() or "0"))
                if stock_units < 0:
                    raise ValueError("Las botellas iniciales no pueden ser negativas.")
                cap_ml = float(self.cap_var.get()) if self.cap_var.get().strip() else None
            elif cat_enum == ProductType.FRAGRANCE_DECANT:
                stock_ml = float(self.stock_var.get().strip() or "0")
                if stock_ml < 0:
                    raise ValueError("Los mililitros iniciales no pueden ser negativos.")
                cap_ml = float(self.cap_var.get()) if self.cap_var.get().strip() else None
            elif cat_enum == ProductType.FOOTWEAR:
                olfactory = olfactory if olfactory != "N/A" else "N/A"
                sizes = []
                for chunk in self.sizes_var.get().split(","):
                    if ":" in chunk:
                        sz, cnt = chunk.split(":", 1)
                        qty_val = int(cnt.strip())
                        if qty_val < 0:
                            raise ValueError("Las existencias por talla no pueden ser negativas.")
                        if sz.strip():
                            sizes.append((sz.strip(), qty_val))
                if not sizes:
                    raise ValueError("Debes ingresar al menos una talla válida (ej. US 9.5:2).")

            self.inventory_service.register_product(
                sku=sku,
                name=name,
                brand=brand,
                category=cat_enum,
                unit_price=price,
                olfactory_family=olfactory,
                stock_units=stock_units,
                stock_ml=stock_ml,
                bottle_capacity_ml=cap_ml,
                sizes=sizes,
            )

            self.feedback_label.config(text=f"Guardado: [{sku.upper()}] {name}", fg=SUCCESS)
            self.reset_form()
            self.on_saved(name)
            return True
        except Exception as e:
            self.feedback_label.config(text=str(e), fg=DANGER)
            messagebox.showerror("Error al Guardar Producto", str(e), parent=self)
            return False


class AddProductModal(tk.Toplevel):
    """Modal de alta rápida de productos con botón Guardar Producto siempre visible."""

    def __init__(self, parent: tk.Misc, inventory_service: InventoryService, on_saved: Callable[[str], None]):
        super().__init__(parent)
        self.title("Nuevo Producto • Vellor POS")
        self.geometry("680x440")
        self.minsize(600, 390)
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        self.configure(bg=SURFACE)

        wrap = tk.Frame(self, bg=SURFACE, padx=22, pady=18)
        wrap.pack(fill="both", expand=True)

        tk.Label(wrap, text="Registrar Nuevo Producto", font=FONT_TITLE, bg=SURFACE, fg=TEXT_PRIMARY).pack(anchor="w")
        tk.Label(
            wrap,
            text="Completa los datos del perfume, decant o calzado (incluyendo su familia olfativa)",
            font=FONT_SMALL,
            bg=SURFACE,
            fg=TEXT_MUTED,
        ).pack(anchor="w", pady=(2, 14))

        def _handle_saved(prod_name: str):
            on_saved(prod_name)
            messagebox.showinfo(
                "Producto Guardado",
                f"'{prod_name}' se registró correctamente en el inventario.",
                parent=self,
            )
            self.destroy()

        self.form_panel = ProductFormPanel(
            wrap,
            inventory_service=inventory_service,
            on_saved=_handle_saved,
            bg=SURFACE,
            on_cancel=self.destroy,
        )
        self.form_panel.pack(fill="both", expand=True)

        self._center_window(parent.winfo_toplevel())

    def _center_window(self, parent: tk.Misc):
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")


class InventoryView(ttk.Frame):
    def __init__(
        self,
        parent: ttk.Notebook,
        inventory_service: InventoryService,
        on_catalog_changed: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent, padding=16)
        self.inventory_service = inventory_service
        self.on_catalog_changed = on_catalog_changed
        self.selected_product: Optional[Product] = None
        self.products_cache: list[Product] = []

        self._build_ui()
        self.refresh_inventory()

    def _build_ui(self):
        main_card = create_card(self, padding=16)
        main_card.pack(fill="both", expand=True)
        body = main_card.body

        # 1. PRODUCTOS PRIMERO: Encabezado, filtros y tabla principal en la parte superior
        header = tk.Frame(body, bg=SURFACE)
        header.pack(side="top", fill="x", pady=(0, 8))

        tk.Label(
            header,
            text="Productos en Inventario",
            font=FONT_TITLE,
            bg=SURFACE,
            fg=TEXT_PRIMARY,
        ).pack(side="left")

        btn_group = tk.Frame(header, bg=SURFACE)
        btn_group.pack(side="right")
        create_flat_button(
            btn_group,
            text="Editar Precio",
            command=self._focus_edit_price_tab,
            variant="accent",
            padx=14,
            pady=6,
            font=FONT_SMALL_BOLD,
        ).pack(side="left", padx=(0, 8))
        create_flat_button(
            btn_group,
            text="+ Nuevo Producto (Ventana)",
            command=self._open_add_modal,
            variant="primary",
            padx=14,
            pady=6,
            font=FONT_SMALL_BOLD,
        ).pack(side="left", padx=(0, 8))
        create_flat_button(
            btn_group,
            text="Actualizar",
            command=self.refresh_inventory,
            variant="secondary",
            padx=12,
            pady=6,
            font=FONT_SMALL_BOLD,
        ).pack(side="left")

        # Filtros (Categoría, Familia Olfativa, Búsqueda)
        filter_row = tk.Frame(body, bg=SURFACE)
        filter_row.pack(side="top", fill="x", pady=(0, 8))

        tk.Label(filter_row, text="Categoría:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.cat_filter_var = tk.StringVar(value="Todos")
        cat_combo = ttk.Combobox(
            filter_row,
            textvariable=self.cat_filter_var,
            values=list(INV_CATEGORY_MAP.keys()),
            state="readonly",
            width=18,
        )
        cat_combo.pack(side="left", padx=(0, 12))
        cat_combo.bind("<<ComboboxSelected>>", lambda e: self._apply_filter())

        tk.Label(filter_row, text="Familia Olfativa:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.olfactory_filter_var = tk.StringVar(value="Todas")
        self.olfactory_filter_combo = ttk.Combobox(
            filter_row,
            textvariable=self.olfactory_filter_var,
            values=["Todas"] + config.OLFACTORY_FAMILIES,
            state="readonly",
            width=18,
        )
        self.olfactory_filter_combo.pack(side="left", padx=(0, 12))
        self.olfactory_filter_combo.bind("<<ComboboxSelected>>", lambda e: self._apply_filter())

        tk.Label(filter_row, text="Buscar SKU / Nombre:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *args: self._apply_filter())
        ttk.Entry(filter_row, textvariable=self.search_var, width=26).pack(side="left", fill="x", expand=True)

        # Controles secundarios anclados abajo (Altas / Reabastecimiento / Alertas)
        self.alert_frame = tk.Frame(
            body,
            bg=SUCCESS_BG,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=12,
            pady=6,
        )
        self.alert_frame.pack(side="bottom", fill="x", pady=(8, 0))
        self.alert_label = tk.Label(
            self.alert_frame,
            text="Analizando niveles de inventario...",
            font=FONT_SMALL_BOLD,
            bg=SUCCESS_BG,
            fg=SUCCESS,
            anchor="w",
        )
        self.alert_label.pack(fill="x")

        # Sub-pestañas secundarias debajo de la tabla de productos
        self.tools_notebook = ttk.Notebook(body)
        self.tools_notebook.pack(side="bottom", fill="x", pady=(8, 0))

        # Sub-pestaña 1: Alta de Producto directa (siempre accesible y funcional)
        add_tab = tk.Frame(self.tools_notebook, bg=SURFACE_ALT, padx=14, pady=12)
        self.tools_notebook.add(add_tab, text="  Alta de Producto  ")
        self.inline_add_form = ProductFormPanel(
            add_tab,
            inventory_service=self.inventory_service,
            on_saved=self._on_inline_product_saved,
            bg=SURFACE_ALT,
        )
        self.inline_add_form.pack(fill="x")

        # Sub-pestaña 2: Edición de Precio de Producto Existente (visualmente distinta a Alta)
        self.price_tab = tk.Frame(self.tools_notebook, bg=SURFACE_ALT, padx=14, pady=12)
        self.tools_notebook.add(self.price_tab, text="  Editar Precio  ")

        price_select_row = tk.Frame(self.price_tab, bg=SURFACE_ALT)
        price_select_row.pack(fill="x", pady=(0, 6))
        tk.Label(
            price_select_row,
            text="Producto existente:",
            font=FONT_SMALL_BOLD,
            bg=SURFACE_ALT,
            fg=TEXT_PRIMARY,
        ).pack(side="left", padx=(0, 8))
        self.price_product_var = tk.StringVar()
        self.price_product_combo = ttk.Combobox(
            price_select_row,
            textvariable=self.price_product_var,
            state="readonly",
            width=55,
        )
        self.price_product_combo.pack(side="left", fill="x", expand=True)
        self.price_product_combo.bind("<<ComboboxSelected>>", self._on_price_combo_selected)

        self.price_info_label = tk.Label(
            self.price_tab,
            text="Selecciona un producto de la tabla o del selector superior para modificar su precio",
            font=FONT_BODY_BOLD,
            bg=SURFACE_ALT,
            fg=TEXT_PRIMARY,
            anchor="w",
        )
        self.price_info_label.pack(fill="x", pady=(2, 8))

        price_controls_row = tk.Frame(self.price_tab, bg=SURFACE_ALT)
        price_controls_row.pack(fill="x")

        tk.Label(
            price_controls_row,
            text="Nuevo Precio ($ MXN):",
            font=FONT_SMALL_BOLD,
            bg=SURFACE_ALT,
            fg=TEXT_PRIMARY,
        ).pack(side="left", padx=(0, 8))
        self.new_price_var = tk.StringVar()
        self.new_price_entry = ttk.Entry(price_controls_row, textvariable=self.new_price_var, width=14)
        self.new_price_entry.pack(side="left", padx=(0, 10))
        self.new_price_entry.bind("<Return>", lambda e: self._execute_price_update())

        self.price_feedback_label = tk.Label(
            price_controls_row,
            text="",
            font=FONT_SMALL_BOLD,
            bg=SURFACE_ALT,
            fg=SUCCESS,
            anchor="w",
        )
        self.price_feedback_label.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.update_price_btn = create_flat_button(
            price_controls_row,
            text="Actualizar Precio",
            command=self._execute_price_update,
            variant="accent",
            padx=18,
            pady=8,
        )
        self.update_price_btn.config(state="disabled")
        self.update_price_btn.pack(side="right")

        # Sub-pestaña 3: Estación de Reabastecimiento
        restock_tab = tk.Frame(self.tools_notebook, bg=SURFACE_ALT, padx=14, pady=12)
        self.tools_notebook.add(restock_tab, text="  Reabastecer Stock  ")

        self.restock_info_label = tk.Label(
            restock_tab,
            text="Selecciona un producto de la tabla superior para reabastecer existencias",
            font=FONT_BODY_BOLD,
            bg=SURFACE_ALT,
            fg=TEXT_PRIMARY,
            anchor="w",
        )
        self.restock_info_label.pack(fill="x", pady=(0, 8))

        controls_row = tk.Frame(restock_tab, bg=SURFACE_ALT)
        controls_row.pack(fill="x")

        self.restock_controls_frame = tk.Frame(controls_row, bg=SURFACE_ALT)
        self.restock_controls_frame.pack(side="left", fill="x", expand=True)

        self.restock_btn = create_flat_button(
            controls_row,
            text="Reabastecer Stock",
            command=self._execute_restock,
            variant="primary",
            padx=18,
            pady=8,
        )
        self.restock_btn.config(state="disabled")
        self.restock_btn.pack(side="right")

        # Tabla Principal de Productos (en la parte superior, expandible)
        table_wrap = tk.Frame(body, bg=SURFACE, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        table_wrap.pack(side="top", fill="both", expand=True)

        cols = ("id", "sku", "brand", "name", "olfactory", "category", "price", "stock", "status")
        self.tree = ttk.Treeview(table_wrap, columns=cols, show="headings", selectmode="browse", height=6)

        self.tree.heading("id", text="ID")
        self.tree.heading("sku", text="SKU")
        self.tree.heading("brand", text="Marca")
        self.tree.heading("name", text="Producto")
        self.tree.heading("olfactory", text="Familia Olfativa")
        self.tree.heading("category", text="Categoría")
        self.tree.heading("price", text="Precio")
        self.tree.heading("stock", text="Existencias")
        self.tree.heading("status", text="Estado")

        self.tree.column("id", width=40, anchor="center")
        self.tree.column("sku", width=110, anchor="w")
        self.tree.column("brand", width=120, anchor="w")
        self.tree.column("name", width=175, anchor="w")
        self.tree.column("olfactory", width=125, anchor="center")
        self.tree.column("category", width=115, anchor="center")
        self.tree.column("price", width=80, anchor="e")
        self.tree.column("stock", width=230, anchor="w")
        self.tree.column("status", width=95, anchor="center")

        self.tree.tag_configure("even", background=SURFACE)
        self.tree.tag_configure("odd", background=SURFACE_ALT)
        self.tree.tag_configure("low", background=DANGER_BG, foreground=DANGER)

        scroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.tree.bind("<<TreeviewSelect>>", self._on_product_selected)

    def _open_add_modal(self):
        AddProductModal(self.winfo_toplevel(), self.inventory_service, self._on_modal_product_saved)

    def _on_inline_product_saved(self, prod_name: str):
        self.refresh_inventory()
        if self.on_catalog_changed:
            self.on_catalog_changed()
        messagebox.showinfo("Producto Registrado", f"'{prod_name}' se agregó al inventario correctamente.", parent=self)

    def _on_modal_product_saved(self, _prod_name: str):
        self.refresh_inventory()
        if self.on_catalog_changed:
            self.on_catalog_changed()

    def refresh_inventory(self, keep_selected_id: Optional[int] = None):
        """Recarga el inventario completo y actualiza alertas, selector de precios y familias."""
        self.products_cache = self.inventory_service.get_catalog()
        all_families = list(config.OLFACTORY_FAMILIES)
        for p in self.products_cache:
            if p.olfactory_family and p.olfactory_family not in all_families:
                all_families.append(p.olfactory_family)
        self.olfactory_filter_combo["values"] = ["Todas"] + all_families

        combo_items = [
            f"{p.id} | [{p.sku}] {p.brand} — {p.name} ({p.formatted_price})"
            for p in self.products_cache
        ]
        self.price_product_combo["values"] = combo_items

        self._apply_filter()
        self._update_alert_banner()

        if keep_selected_id is not None and str(keep_selected_id) in self.tree.get_children():
            self.tree.selection_set(str(keep_selected_id))
            self.tree.see(str(keep_selected_id))
            self._load_selected_product(keep_selected_id)
        elif self.selected_product and str(self.selected_product.id) in self.tree.get_children():
            self.tree.selection_set(str(self.selected_product.id))
            self._load_selected_product(self.selected_product.id)

    def _focus_edit_price_tab(self):
        """Cambia a la sub-pestaña Editar Precio y enfoca el campo numérico."""
        self.tools_notebook.select(self.price_tab)
        self.new_price_entry.focus_set()

    def _on_price_combo_selected(self, _event):
        """Sincroniza el producto elegido en el selector de Editar Precio con la tabla."""
        raw = self.price_product_var.get().strip()
        if "|" not in raw:
            return
        try:
            p_id = int(raw.split("|", 1)[0].strip())
        except ValueError:
            return
        if str(p_id) in self.tree.get_children():
            self.tree.selection_set(str(p_id))
            self.tree.see(str(p_id))
        self._load_selected_product(p_id)

    def _update_alert_banner(self):
        alerts = self.inventory_service.get_low_stock_alerts()
        if not alerts:
            self.alert_frame.config(bg=SUCCESS_BG)
            self.alert_label.config(
                text="Inventario Saludable: Todos los perfumes, decants y tallas tienen existencias suficientes.",
                bg=SUCCESS_BG,
                fg=SUCCESS,
            )
        else:
            item_names = ", ".join(f"{a['name']} ({a['stock_summary']})" for a in alerts[:3])
            more_str = f" y {len(alerts) - 3} más" if len(alerts) > 3 else ""
            self.alert_frame.config(bg=DANGER_BG)
            self.alert_label.config(
                text=f"ALERTA DE STOCK BAJO — {len(alerts)} producto(s) por reabastecer: {item_names}{more_str}",
                bg=DANGER_BG,
                fg=DANGER,
            )

    def _apply_filter(self):
        filter_code = INV_CATEGORY_MAP.get(self.cat_filter_var.get(), "ALL")
        olfactory_filter = self.olfactory_filter_var.get()
        query = self.search_var.get().strip().lower()

        filtered = self.products_cache
        if filter_code == "LOW_STOCK_ONLY":
            filtered = [p for p in filtered if p.is_low_stock()]
        elif filter_code != "ALL":
            filtered = [p for p in filtered if p.category.value == filter_code]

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

        self.tree.delete(*self.tree.get_children())
        for idx, p in enumerate(filtered):
            is_low = p.is_low_stock()
            status_text = "STOCK BAJO" if is_low else "ÓPTIMO"
            tag = "low" if is_low else ("even" if idx % 2 == 0 else "odd")
            self.tree.insert(
                "",
                "end",
                iid=str(p.id),
                tags=(tag,),
                values=(
                    p.id,
                    p.sku,
                    p.brand,
                    p.name,
                    p.olfactory_family,
                    p.category.display_name,
                    p.formatted_price,
                    p.stock_summary,
                    status_text,
                ),
            )

    def _on_product_selected(self, _event):
        selected_ids = self.tree.selection()
        if not selected_ids:
            return
        self._load_selected_product(int(selected_ids[0]))

    def _load_selected_product(self, p_id: int):
        """Carga los datos del producto seleccionado en Editar Precio y Reabastecer Stock."""
        self.selected_product = self.inventory_service.get_product(p_id)
        if not self.selected_product:
            return

        # Sincronizar panel Editar Precio
        combo_label = (
            f"{self.selected_product.id} | [{self.selected_product.sku}] "
            f"{self.selected_product.brand} — {self.selected_product.name} ({self.selected_product.formatted_price})"
        )
        self.price_product_var.set(combo_label)
        unit_suffix = "/ml MXN" if self.selected_product.category == ProductType.FRAGRANCE_DECANT else " MXN"
        self.price_info_label.config(
            text=(
                f"Editando: {self.selected_product.brand} — {self.selected_product.name} "
                f"| Familia: {self.selected_product.olfactory_family} "
                f"| Precio actual: ${self.selected_product.unit_price:.2f}{unit_suffix}"
            ),
            fg=PRIMARY,
        )
        self.new_price_var.set(f"{self.selected_product.unit_price:.2f}")
        self.update_price_btn.config(state="normal")

        # Sincronizar panel Reabastecer Stock
        for w in self.restock_controls_frame.winfo_children():
            w.destroy()

        self.restock_info_label.config(
            text=f"Reabasteciendo: [{self.selected_product.sku}] {self.selected_product.brand} — {self.selected_product.name}",
            fg=PRIMARY,
        )
        self.restock_btn.config(state="normal")

        if self.selected_product.category == ProductType.FRAGRANCE_SEALED:
            tk.Label(self.restock_controls_frame, text="Agregar Botellas Selladas:", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left", padx=(0, 8))
            self.restock_qty_var = tk.StringVar(value="5")
            ttk.Spinbox(self.restock_controls_frame, from_=1, to=100, textvariable=self.restock_qty_var, width=6).pack(side="left")

        elif self.selected_product.category == ProductType.FRAGRANCE_DECANT:
            tk.Label(
                self.restock_controls_frame,
                text=f"Agregar Mililitros (Actual: {self.selected_product.stock_ml:.1f} ml):",
                font=FONT_SMALL_BOLD,
                bg=SURFACE_ALT,
                fg=TEXT_PRIMARY,
            ).pack(side="left", padx=(0, 8))
            self.restock_qty_var = tk.StringVar(value="50.0")
            ttk.Spinbox(
                self.restock_controls_frame,
                from_=5.0,
                to=500.0,
                increment=5.0,
                textvariable=self.restock_qty_var,
                width=7,
            ).pack(side="left", padx=(0, 4))
            tk.Label(self.restock_controls_frame, text="ml", font=FONT_SMALL, bg=SURFACE_ALT, fg=TEXT_MUTED).pack(side="left")

        elif self.selected_product.category == ProductType.FOOTWEAR:
            tk.Label(self.restock_controls_frame, text="Talla:", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left", padx=(0, 6))
            self.restock_size_var = tk.StringVar()
            existing_sizes = [s.size for s in self.selected_product.sizes]
            if existing_sizes:
                self.restock_size_var.set(existing_sizes[0])
            ttk.Combobox(
                self.restock_controls_frame,
                textvariable=self.restock_size_var,
                values=existing_sizes or ["US 8.5", "US 9.0", "US 9.5", "US 10.0", "US 10.5", "US 11.0"],
                width=12,
            ).pack(side="left", padx=(0, 12))

            tk.Label(self.restock_controls_frame, text="Pares a Agregar:", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left", padx=(0, 6))
            self.restock_qty_var = tk.StringVar(value="2")
            ttk.Spinbox(self.restock_controls_frame, from_=1, to=50, textvariable=self.restock_qty_var, width=5).pack(side="left")

    def _execute_restock(self):
        if not self.selected_product:
            return

        size = None
        if self.selected_product.category == ProductType.FOOTWEAR:
            size = self.restock_size_var.get().strip()
            if not size:
                messagebox.showwarning("Talla Requerida", "Por favor indica la talla del calzado.", parent=self)
                return

        try:
            qty = float(self.restock_qty_var.get())
            if qty <= 0:
                messagebox.showwarning("Cantidad Inválida", "La cantidad debe ser mayor a cero.", parent=self)
                return

            self.inventory_service.restock(self.selected_product.id, qty, size=size)
            messagebox.showinfo(
                "Reabastecimiento Completado",
                f"Stock actualizado correctamente para {self.selected_product.name}.",
                parent=self,
            )
            self.refresh_inventory(keep_selected_id=self.selected_product.id)
            if self.on_catalog_changed:
                self.on_catalog_changed()

        except Exception as e:
            messagebox.showerror("Error al Reabastecer", str(e), parent=self)

    def _execute_price_update(self):
        """Valida el nuevo precio MXN, actualiza SQLite, refresca UI y notifica al POS."""
        if not self.selected_product:
            messagebox.showwarning("Producto Requerido", "Selecciona primero un producto para editar su precio.", parent=self)
            return

        raw_price = self.new_price_var.get().strip()
        if not raw_price:
            msg = "Ingresa un precio válido en MXN (no puede estar vacío)."
            self.price_feedback_label.config(text=msg, fg=DANGER)
            messagebox.showwarning("Precio Inválido", msg, parent=self)
            return

        try:
            parsed_price = float(raw_price)
        except ValueError:
            msg = f"'{raw_price}' no es un número válido. Ingresa solo valores numéricos."
            self.price_feedback_label.config(text=msg, fg=DANGER)
            messagebox.showwarning("Precio Inválido", msg, parent=self)
            return

        try:
            updated_prod, prev_price = self.inventory_service.update_product_price(
                self.selected_product.id, parsed_price
            )
            unit_suffix = "/ml" if updated_prod.category == ProductType.FRAGRANCE_DECANT else ""
            confirm_msg = (
                f"{updated_prod.name}: ${prev_price:.2f}{unit_suffix} -> "
                f"${updated_prod.unit_price:.2f}{unit_suffix} MXN"
            )
            self.price_feedback_label.config(text=f"Actualizado: {confirm_msg}", fg=SUCCESS)
            self.refresh_inventory(keep_selected_id=updated_prod.id)
            if self.on_catalog_changed:
                self.on_catalog_changed()
            messagebox.showinfo(
                "Precio Actualizado",
                f"Precio actualizado correctamente para:\n{updated_prod.brand} — {updated_prod.name}\n\n"
                f"Precio anterior: ${prev_price:.2f}{unit_suffix} MXN\n"
                f"Nuevo precio: ${updated_prod.unit_price:.2f}{unit_suffix} MXN",
                parent=self,
            )
        except Exception as e:
            self.price_feedback_label.config(text=str(e), fg=DANGER)
            messagebox.showerror("Error al Actualizar Precio", str(e), parent=self)
