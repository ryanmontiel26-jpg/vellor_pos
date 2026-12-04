"""Vista de Inventario: monitoreo de existencias, alertas, alta y reabastecimiento."""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable, Optional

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


class AddProductModal(tk.Toplevel):
    """Modal limpio para dar de alta nuevos perfumes sellados, decants o calzado."""

    def __init__(self, parent: tk.Misc, inventory_service: InventoryService, on_saved: Callable[[], None]):
        super().__init__(parent)
        self.title("Nuevo Producto • Vellor POS")
        self.geometry("480x500")
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        self.configure(bg=SURFACE)

        self.inventory_service = inventory_service
        self.on_saved = on_saved

        self._build_ui()
        self._center_window(parent.winfo_toplevel())

    def _center_window(self, parent: tk.Misc):
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _build_ui(self):
        wrap = tk.Frame(self, bg=SURFACE, padx=22, pady=18)
        wrap.pack(fill="both", expand=True)

        tk.Label(wrap, text="Registrar Nuevo Producto", font=FONT_TITLE, bg=SURFACE, fg=TEXT_PRIMARY).pack(anchor="w")
        tk.Label(wrap, text="Completa los datos según el tipo de artículo", font=FONT_SMALL, bg=SURFACE, fg=TEXT_MUTED).pack(anchor="w", pady=(2, 14))

        form = tk.Frame(wrap, bg=SURFACE)
        form.pack(fill="x")

        self.sku_var = tk.StringVar()
        self.brand_var = tk.StringVar()
        self.name_var = tk.StringVar()
        self.cat_var = tk.StringVar(value="Perfume Sellado")
        self.price_var = tk.StringVar()
        self.stock_var = tk.StringVar(value="5")
        self.cap_var = tk.StringVar(value="100")
        self.sizes_var = tk.StringVar(value="US 9.0:2, US 9.5:2, US 10.0:2")

        self._add_field(form, "Código SKU:", self.sku_var)
        self._add_field(form, "Marca:", self.brand_var)
        self._add_field(form, "Nombre del Producto:", self.name_var)

        row_cat = tk.Frame(form, bg=SURFACE)
        row_cat.pack(fill="x", pady=5)
        tk.Label(row_cat, text="Categoría:", width=20, anchor="w", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_PRIMARY).pack(side="left")
        cat_combo = ttk.Combobox(
            row_cat,
            textvariable=self.cat_var,
            values=["Perfume Sellado", "Decant (ml)", "Calzado / Sneaker"],
            state="readonly",
        )
        cat_combo.pack(side="left", fill="x", expand=True)
        cat_combo.bind("<<ComboboxSelected>>", lambda e: self._toggle_category_fields())

        self._add_field(form, "Precio Unitario ($ / $/ml):", self.price_var)

        self.dynamic_frame = tk.Frame(form, bg=SURFACE)
        self.dynamic_frame.pack(fill="x", pady=4)
        self._toggle_category_fields()

        btn_row = tk.Frame(wrap, bg=SURFACE)
        btn_row.pack(fill="x", side="bottom", pady=(16, 0))

        create_flat_button(btn_row, "Cancelar", self.destroy, variant="secondary").pack(side="right", padx=(8, 0))
        create_flat_button(btn_row, "Guardar Producto", self._save, variant="primary").pack(side="right")

    def _add_field(self, parent: tk.Frame, label: str, var: tk.StringVar):
        row = tk.Frame(parent, bg=SURFACE)
        row.pack(fill="x", pady=5)
        tk.Label(row, text=label, width=20, anchor="w", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_PRIMARY).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)

    def _toggle_category_fields(self):
        for w in self.dynamic_frame.winfo_children():
            w.destroy()

        cat = self.cat_var.get()
        if cat == "Perfume Sellado":
            self._add_field(self.dynamic_frame, "Botellas iniciales:", self.stock_var)
            self._add_field(self.dynamic_frame, "Capacidad (ml):", self.cap_var)
        elif cat == "Decant (ml)":
            self._add_field(self.dynamic_frame, "Mililitros iniciales:", self.stock_var)
            self._add_field(self.dynamic_frame, "Capacidad botella (ml):", self.cap_var)
        elif cat == "Calzado / Sneaker":
            self._add_field(self.dynamic_frame, "Tallas (Talla:Cant):", self.sizes_var)
            tk.Label(
                self.dynamic_frame,
                text="Ejemplo: US 8.5:1, US 9.0:3, US 10.0:2",
                font=FONT_SMALL,
                bg=SURFACE,
                fg=TEXT_MUTED,
            ).pack(anchor="e")

    def _save(self):
        cat_map = {
            "Perfume Sellado": ProductType.FRAGRANCE_SEALED,
            "Decant (ml)": ProductType.FRAGRANCE_DECANT,
            "Calzado / Sneaker": ProductType.FOOTWEAR,
        }
        cat_enum = cat_map[self.cat_var.get()]

        try:
            price = float(self.price_var.get())
            stock_units = 0
            stock_ml = 0.0
            cap_ml = None
            sizes = None

            if cat_enum == ProductType.FRAGRANCE_SEALED:
                stock_units = int(float(self.stock_var.get()))
                cap_ml = float(self.cap_var.get()) if self.cap_var.get().strip() else None
            elif cat_enum == ProductType.FRAGRANCE_DECANT:
                stock_ml = float(self.stock_var.get())
                cap_ml = float(self.cap_var.get()) if self.cap_var.get().strip() else None
            elif cat_enum == ProductType.FOOTWEAR:
                sizes = []
                for chunk in self.sizes_var.get().split(","):
                    if ":" in chunk:
                        sz, cnt = chunk.split(":", 1)
                        sizes.append((sz.strip(), int(cnt.strip())))
                if not sizes:
                    raise ValueError("Debes ingresar al menos una talla válida (ej. US 9.5:2).")

            self.inventory_service.register_product(
                sku=self.sku_var.get(),
                name=self.name_var.get(),
                brand=self.brand_var.get(),
                category=cat_enum,
                unit_price=price,
                stock_units=stock_units,
                stock_ml=stock_ml,
                bottle_capacity_ml=cap_ml,
                sizes=sizes,
            )
            messagebox.showinfo("Producto Guardado", "El producto se registró correctamente en el inventario.", parent=self)
            self.on_saved()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Error al Guardar", str(e), parent=self)


class InventoryView(ttk.Frame):
    def __init__(self, parent: ttk.Notebook, inventory_service: InventoryService):
        super().__init__(parent, padding=16)
        self.inventory_service = inventory_service
        self.selected_product: Optional[Product] = None
        self.products_cache: list[Product] = []

        self._build_ui()
        self.refresh_inventory()

    def _build_ui(self):
        main_card = create_card(self, padding=16)
        main_card.pack(fill="both", expand=True)
        body = main_card.body

        # Encabezado y Botones de Acción
        header = tk.Frame(body, bg=SURFACE)
        header.pack(fill="x", pady=(0, 10))

        tk.Label(
            header,
            text="Inventario en Vivo y Reabastecimiento",
            font=FONT_TITLE,
            bg=SURFACE,
            fg=TEXT_PRIMARY,
        ).pack(side="left")

        btn_group = tk.Frame(header, bg=SURFACE)
        btn_group.pack(side="right")
        create_flat_button(
            btn_group,
            text="+ Nuevo Producto",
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

        # Banner de Alertas de Stock Bajo
        self.alert_frame = tk.Frame(
            body,
            bg=SUCCESS_BG,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        self.alert_frame.pack(fill="x", pady=(0, 12))
        self.alert_label = tk.Label(
            self.alert_frame,
            text="Analizando niveles de inventario...",
            font=FONT_BODY_BOLD,
            bg=SUCCESS_BG,
            fg=SUCCESS,
            anchor="w",
        )
        self.alert_label.pack(fill="x")

        # Filtros
        filter_row = tk.Frame(body, bg=SURFACE)
        filter_row.pack(fill="x", pady=(0, 10))

        tk.Label(filter_row, text="Filtrar por:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 6))
        self.cat_filter_var = tk.StringVar(value="Todos")
        cat_combo = ttk.Combobox(
            filter_row,
            textvariable=self.cat_filter_var,
            values=list(INV_CATEGORY_MAP.keys()),
            state="readonly",
            width=20,
        )
        cat_combo.pack(side="left", padx=(0, 16))
        cat_combo.bind("<<ComboboxSelected>>", lambda e: self._apply_filter())

        tk.Label(filter_row, text="Buscar SKU / Nombre:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 6))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *args: self._apply_filter())
        ttk.Entry(filter_row, textvariable=self.search_var, width=28).pack(side="left")

        # Tabla Principal
        table_wrap = tk.Frame(body, bg=SURFACE, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        table_wrap.pack(fill="both", expand=True, pady=(0, 12))

        cols = ("id", "sku", "brand", "name", "category", "price", "stock", "status")
        self.tree = ttk.Treeview(table_wrap, columns=cols, show="headings", selectmode="browse")

        self.tree.heading("id", text="ID")
        self.tree.heading("sku", text="SKU")
        self.tree.heading("brand", text="Marca")
        self.tree.heading("name", text="Producto")
        self.tree.heading("category", text="Categoría")
        self.tree.heading("price", text="Precio")
        self.tree.heading("stock", text="Desglose de Existencias")
        self.tree.heading("status", text="Estado")

        self.tree.column("id", width=45, anchor="center")
        self.tree.column("sku", width=115, anchor="w")
        self.tree.column("brand", width=130, anchor="w")
        self.tree.column("name", width=190, anchor="w")
        self.tree.column("category", width=125, anchor="center")
        self.tree.column("price", width=85, anchor="e")
        self.tree.column("stock", width=260, anchor="w")
        self.tree.column("status", width=105, anchor="center")

        self.tree.tag_configure("even", background=SURFACE)
        self.tree.tag_configure("odd", background=SURFACE_ALT)
        self.tree.tag_configure("low", background=DANGER_BG, foreground=DANGER)

        scroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.tree.bind("<<TreeviewSelect>>", self._on_product_selected)

        # Estación de Reabastecimiento
        restock_box = tk.Frame(
            body,
            bg=SURFACE_ALT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        restock_box.pack(fill="x")

        self.restock_info_label = tk.Label(
            restock_box,
            text="Selecciona un producto de la tabla superior para reabastecer existencias",
            font=FONT_BODY_BOLD,
            bg=SURFACE_ALT,
            fg=TEXT_PRIMARY,
            anchor="w",
        )
        self.restock_info_label.pack(fill="x", pady=(0, 8))

        controls_row = tk.Frame(restock_box, bg=SURFACE_ALT)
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

    def _open_add_modal(self):
        AddProductModal(self.winfo_toplevel(), self.inventory_service, self.refresh_inventory)

    def refresh_inventory(self):
        """Recarga el inventario completo y actualiza alertas."""
        self.products_cache = self.inventory_service.get_catalog()
        self._apply_filter()
        self._update_alert_banner()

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
        query = self.search_var.get().strip().lower()

        filtered = self.products_cache
        if filter_code == "LOW_STOCK_ONLY":
            filtered = [p for p in filtered if p.is_low_stock()]
        elif filter_code != "ALL":
            filtered = [p for p in filtered if p.category.value == filter_code]

        if query:
            filtered = [
                p for p in filtered
                if query in p.name.lower() or query in p.brand.lower() or query in p.sku.lower()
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
                    p.category.display_name,
                    p.formatted_price,
                    p.stock_summary,
                    status_text,
                ),
            )

    def _on_product_selected(self, event):
        selected_ids = self.tree.selection()
        if not selected_ids:
            return

        p_id = int(selected_ids[0])
        self.selected_product = self.inventory_service.get_product(p_id)
        if not self.selected_product:
            return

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
            self.refresh_inventory()
            self._on_product_selected(None)

        except Exception as e:
            messagebox.showerror("Error al Reabastecer", str(e), parent=self)
