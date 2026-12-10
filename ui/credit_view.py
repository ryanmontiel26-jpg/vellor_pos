"""Vista de Administración de Créditos / Compras a Meses e Historial de Movimientos."""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable, Optional

from models.credit import CreditAccount, CreditActionType, CreditStatus
from services.credit_service import CreditService
from ui.theme import (
    ACCENT_GOLD, BORDER_SUBTLE, DANGER, DANGER_BG, FONT_BODY, FONT_BODY_BOLD,
    FONT_KPI, FONT_SMALL, FONT_SMALL_BOLD, FONT_SUBTITLE, FONT_TITLE,
    PRIMARY, SUCCESS, SUCCESS_BG, SURFACE, SURFACE_ALT,
    TEXT_MUTED, TEXT_PRIMARY, create_card, create_flat_button,
)

STATUS_FILTERS = {
    "Todas": None,
    "Activas": CreditStatus.ACTIVE,
    "Liquidadas": CreditStatus.SETTLED,
}

ADJUST_ACTION_MAP = {
    "Descuento / Bonificación (-)": CreditActionType.DISCOUNT,
    "Cargo Adicional (+)": CreditActionType.SURCHARGE,
    "Ajuste Manual (+/-)": CreditActionType.ADJUSTMENT,
}


class CreditView(ttk.Frame):
    def __init__(
        self,
        parent: ttk.Notebook,
        credit_service: CreditService,
        on_credit_updated: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent, padding=16)
        self.credit_service = credit_service
        self.on_credit_updated = on_credit_updated

        self.accounts_cache: list[CreditAccount] = []
        self.selected_account: Optional[CreditAccount] = None

        self._build_ui()
        self.refresh_accounts()

    def _build_ui(self):
        # Fila superior de KPIs de cartera
        kpi_grid = ttk.Frame(self)
        kpi_grid.pack(fill="x", pady=(0, 12))
        for col in range(4):
            kpi_grid.columnconfigure(col, weight=1, uniform="credit_kpi")

        self.kpi_active_lbl = self._create_kpi_card(kpi_grid, 0, "CUENTAS ACTIVAS", "0", PRIMARY)
        self.kpi_remaining_lbl = self._create_kpi_card(kpi_grid, 1, "SALDO POR COBRAR", "$0.00", ACCENT_GOLD)
        self.kpi_settled_lbl = self._create_kpi_card(kpi_grid, 2, "CUENTAS LIQUIDADAS", "0", SUCCESS)
        self.kpi_collected_lbl = self._create_kpi_card(kpi_grid, 3, "TOTAL COBRADO", "$0.00", TEXT_PRIMARY)

        # Cuerpo principal en 2 columnas (Cuentas a la izquierda, Detalle + Historial a la derecha)
        body_grid = ttk.Frame(self)
        body_grid.pack(fill="both", expand=True)
        body_grid.columnconfigure(0, weight=5, uniform="credit_cols")
        body_grid.columnconfigure(1, weight=6, uniform="credit_cols")
        body_grid.rowconfigure(0, weight=1)

        self._build_accounts_panel(body_grid)
        self._build_detail_panel(body_grid)

    def _create_kpi_card(self, parent: ttk.Frame, col: int, title: str, init_val: str, fg: str) -> tk.Label:
        padx = (0, 8) if col == 0 else ((8, 0) if col == 3 else (8, 8))
        card = create_card(parent, padding=12)
        card.grid(row=0, column=col, sticky="nsew", padx=padx)
        body = card.body
        tk.Label(body, text=title, font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(anchor="w")
        lbl = tk.Label(body, text=init_val, font=FONT_KPI, bg=SURFACE, fg=fg)
        lbl.pack(anchor="w", pady=(4, 0))
        return lbl

    def _build_accounts_panel(self, parent: ttk.Frame):
        card = create_card(parent, padding=14)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        body = card.body

        top_row = tk.Frame(body, bg=SURFACE)
        top_row.pack(fill="x", pady=(0, 8))
        tk.Label(top_row, text="Cuentas a Crédito / Meses", font=FONT_TITLE, bg=SURFACE, fg=TEXT_PRIMARY).pack(side="left")
        create_flat_button(
            top_row, text="Actualizar", command=self.refresh_accounts, variant="secondary", padx=12, pady=5, font=FONT_SMALL_BOLD
        ).pack(side="right")

        filter_row = tk.Frame(body, bg=SURFACE)
        filter_row.pack(fill="x", pady=(0, 8))
        tk.Label(filter_row, text="Estado:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.status_filter_var = tk.StringVar(value="Todas")
        status_combo = ttk.Combobox(
            filter_row,
            textvariable=self.status_filter_var,
            values=list(STATUS_FILTERS.keys()),
            state="readonly",
            width=14,
        )
        status_combo.pack(side="left", padx=(0, 10))
        status_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_accounts())

        tk.Label(filter_row, text="Buscar:", font=FONT_SMALL_BOLD, bg=SURFACE, fg=TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *args: self._apply_filter())
        ttk.Entry(filter_row, textvariable=self.search_var).pack(side="left", fill="x", expand=True)

        table_wrap = tk.Frame(body, bg=SURFACE, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        table_wrap.pack(fill="both", expand=True)

        cols = ("receipt", "customer", "months", "original", "monthly", "balance", "status")
        self.accounts_tree = ttk.Treeview(table_wrap, columns=cols, show="headings", selectmode="browse")
        self.accounts_tree.heading("receipt", text="Folio")
        self.accounts_tree.heading("customer", text="Cliente")
        self.accounts_tree.heading("months", text="Plazo")
        self.accounts_tree.heading("original", text="Original")
        self.accounts_tree.heading("monthly", text="Mensualidad")
        self.accounts_tree.heading("balance", text="Saldo Rest.")
        self.accounts_tree.heading("status", text="Estado")

        self.accounts_tree.column("receipt", width=125, anchor="w")
        self.accounts_tree.column("customer", width=110, anchor="w")
        self.accounts_tree.column("months", width=55, anchor="center")
        self.accounts_tree.column("original", width=75, anchor="e")
        self.accounts_tree.column("monthly", width=80, anchor="e")
        self.accounts_tree.column("balance", width=80, anchor="e")
        self.accounts_tree.column("status", width=80, anchor="center")

        self.accounts_tree.tag_configure("active", background=SURFACE)
        self.accounts_tree.tag_configure("settled", background=SUCCESS_BG, foreground=SUCCESS)

        scroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.accounts_tree.yview)
        self.accounts_tree.configure(yscrollcommand=scroll.set)
        self.accounts_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.accounts_tree.bind("<<TreeviewSelect>>", self._on_account_selected)

    def _build_detail_panel(self, parent: ttk.Frame):
        card = create_card(parent, padding=14)
        card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        body = card.body

        # Encabezado de cuenta seleccionada
        self.detail_title_label = tk.Label(
            body,
            text="Selecciona una cuenta para gestionar abonos y ver movimientos",
            font=FONT_SUBTITLE,
            bg=SURFACE,
            fg=TEXT_PRIMARY,
            anchor="w",
        )
        self.detail_title_label.pack(fill="x", pady=(0, 8))

        # Tarjeta resumen de saldo
        summary_box = tk.Frame(
            body,
            bg=SURFACE_ALT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        summary_box.pack(fill="x", pady=(0, 10))
        summary_box.columnconfigure(0, weight=1)
        summary_box.columnconfigure(1, weight=1)
        summary_box.columnconfigure(2, weight=1)

        self.det_balance_lbl = self._mini_stat(summary_box, 0, "SALDO RESTANTE", "$0.00", DANGER)
        self.det_paid_lbl = self._mini_stat(summary_box, 1, "ABONADO", "$0.00", SUCCESS)
        self.det_status_lbl = self._mini_stat(summary_box, 2, "ESTADO", "—", TEXT_PRIMARY)

        # Panel de Acciones: Registrar Abono & Ajustes
        actions_box = tk.Frame(
            body,
            bg=SURFACE_ALT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        actions_box.pack(fill="x", pady=(0, 10))

        # Fila 1: Abono
        pay_row = tk.Frame(actions_box, bg=SURFACE_ALT)
        pay_row.pack(fill="x", pady=(0, 6))
        tk.Label(pay_row, text="Abono ($ MXN):", width=15, anchor="w", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left")
        self.pay_amount_var = tk.StringVar()
        ttk.Entry(pay_row, textvariable=self.pay_amount_var, width=12).pack(side="left", padx=(0, 6))
        create_flat_button(
            pay_row, text="1 Mensualidad", command=self._fill_one_month, variant="secondary", padx=8, pady=4, font=FONT_SMALL
        ).pack(side="left", padx=(0, 4))
        create_flat_button(
            pay_row, text="Liquidar", command=self._fill_full_balance, variant="secondary", padx=8, pady=4, font=FONT_SMALL
        ).pack(side="left", padx=(0, 8))
        self.pay_btn = create_flat_button(
            pay_row, text="Registrar Abono", command=self._register_payment, variant="primary", padx=12, pady=5, font=FONT_SMALL_BOLD
        )
        self.pay_btn.config(state="disabled")
        self.pay_btn.pack(side="right")

        # Fila 2: Nota de movimiento
        note_row = tk.Frame(actions_box, bg=SURFACE_ALT)
        note_row.pack(fill="x", pady=(0, 8))
        tk.Label(note_row, text="Nota (opcional):", width=15, anchor="w", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left")
        self.move_note_var = tk.StringVar()
        ttk.Entry(note_row, textvariable=self.move_note_var).pack(side="left", fill="x", expand=True)

        # Fila 3: Ajustes / Cargos / Descuentos y Estado
        adj_row = tk.Frame(actions_box, bg=SURFACE_ALT)
        adj_row.pack(fill="x")
        tk.Label(adj_row, text="Ajuste / Cargo:", width=15, anchor="w", font=FONT_SMALL_BOLD, bg=SURFACE_ALT, fg=TEXT_PRIMARY).pack(side="left")
        self.adj_type_var = tk.StringVar(value="Descuento / Bonificación (-)")
        ttk.Combobox(
            adj_row,
            textvariable=self.adj_type_var,
            values=list(ADJUST_ACTION_MAP.keys()),
            state="readonly",
            width=25,
        ).pack(side="left", padx=(0, 6))
        self.adj_amount_var = tk.StringVar()
        ttk.Entry(adj_row, textvariable=self.adj_amount_var, width=10).pack(side="left", padx=(0, 6))
        self.adj_btn = create_flat_button(
            adj_row, text="Aplicar Ajuste", command=self._apply_adjustment, variant="accent", padx=10, pady=4, font=FONT_SMALL_BOLD
        )
        self.adj_btn.config(state="disabled")
        self.adj_btn.pack(side="right")

        # Historial de Movimientos (Audit log por cuenta)
        hist_header = tk.Frame(body, bg=SURFACE)
        hist_header.pack(fill="x", pady=(2, 6))
        tk.Label(hist_header, text="Historial de Movimientos de la Cuenta", font=FONT_SUBTITLE, bg=SURFACE, fg=TEXT_PRIMARY).pack(side="left")

        hist_wrap = tk.Frame(body, bg=SURFACE, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        hist_wrap.pack(fill="both", expand=True)

        h_cols = ("timestamp", "action", "delta", "prev", "new", "note")
        self.history_tree = ttk.Treeview(hist_wrap, columns=h_cols, show="headings", selectmode="browse")
        self.history_tree.heading("timestamp", text="Fecha / Hora")
        self.history_tree.heading("action", text="Acción")
        self.history_tree.heading("delta", text="Monto")
        self.history_tree.heading("prev", text="Saldo Ant.")
        self.history_tree.heading("new", text="Saldo Nuevo")
        self.history_tree.heading("note", text="Nota")

        self.history_tree.column("timestamp", width=130, anchor="w")
        self.history_tree.column("action", width=130, anchor="w")
        self.history_tree.column("delta", width=80, anchor="e")
        self.history_tree.column("prev", width=80, anchor="e")
        self.history_tree.column("new", width=85, anchor="e")
        self.history_tree.column("note", width=165, anchor="w")

        self.history_tree.tag_configure("even", background=SURFACE)
        self.history_tree.tag_configure("odd", background=SURFACE_ALT)

        h_scroll = ttk.Scrollbar(hist_wrap, orient="vertical", command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=h_scroll.set)
        self.history_tree.pack(side="left", fill="both", expand=True)
        h_scroll.pack(side="right", fill="y")

    def _mini_stat(self, parent: tk.Frame, col: int, label: str, value: str, fg: str) -> tk.Label:
        box = tk.Frame(parent, bg=SURFACE_ALT)
        box.grid(row=0, column=col, sticky="w", padx=4)
        tk.Label(box, text=label, font=FONT_SMALL, bg=SURFACE_ALT, fg=TEXT_MUTED).pack(anchor="w")
        val_lbl = tk.Label(box, text=value, font=FONT_SUBTITLE, bg=SURFACE_ALT, fg=fg)
        val_lbl.pack(anchor="w")
        return val_lbl

    def refresh_accounts(self, keep_selected_id: Optional[int] = None):
        """Recarga cuentas a crédito, KPIs y mantiene selección si aplica."""
        status_enum = STATUS_FILTERS.get(self.status_filter_var.get())
        self.accounts_cache = self.credit_service.list_accounts(status_filter=status_enum)

        summary = self.credit_service.get_portfolio_summary()
        self.kpi_active_lbl.config(text=str(summary["active_count"]))
        self.kpi_remaining_lbl.config(text=f"${summary['total_remaining']:.2f}")
        self.kpi_settled_lbl.config(text=str(summary["settled_count"]))
        self.kpi_collected_lbl.config(text=f"${summary['total_collected']:.2f}")

        self._apply_filter()

        if keep_selected_id is not None and str(keep_selected_id) in self.accounts_tree.get_children():
            self.accounts_tree.selection_set(str(keep_selected_id))
            self._load_account_detail(keep_selected_id)
        elif self.selected_account and self.selected_account.id and str(self.selected_account.id) in self.accounts_tree.get_children():
            self.accounts_tree.selection_set(str(self.selected_account.id))
            self._load_account_detail(self.selected_account.id)

    def _apply_filter(self):
        query = self.search_var.get().strip().lower()
        filtered = self.accounts_cache
        if query:
            filtered = [
                a for a in filtered
                if query in a.receipt_number.lower() or query in a.customer_name.lower()
            ]

        self.accounts_tree.delete(*self.accounts_tree.get_children())
        for a in filtered:
            tag = "settled" if a.status == CreditStatus.SETTLED else "active"
            self.accounts_tree.insert(
                "",
                "end",
                iid=str(a.id),
                tags=(tag,),
                values=(
                    a.receipt_number,
                    a.customer_name,
                    f"{a.installment_months}m",
                    f"${a.original_total:.2f}",
                    f"${a.monthly_payment:.2f}",
                    f"${a.remaining_balance:.2f}",
                    a.status.display_name,
                ),
            )

    def _on_account_selected(self, _event):
        sel = self.accounts_tree.selection()
        if not sel:
            return
        self._load_account_detail(int(sel[0]))

    def _load_account_detail(self, account_id: int):
        acc = self.credit_service.get_account(account_id)
        if not acc:
            return
        self.selected_account = acc

        self.detail_title_label.config(
            text=f"{acc.receipt_number} • {acc.customer_name} ({acc.installment_months} meses)"
        )
        self.det_balance_lbl.config(
            text=f"${acc.remaining_balance:.2f}",
            fg=SUCCESS if acc.remaining_balance == 0 else DANGER,
        )
        self.det_paid_lbl.config(text=f"${acc.paid_amount:.2f}")
        self.det_status_lbl.config(
            text=acc.status.display_name,
            fg=SUCCESS if acc.status == CreditStatus.SETTLED else PRIMARY,
        )

        self.pay_btn.config(state="normal" if acc.remaining_balance > 0 else "disabled")
        self.adj_btn.config(state="normal")

        # Llenar historial de movimientos
        self.history_tree.delete(*self.history_tree.get_children())
        for idx, mv in enumerate(acc.history):
            ts = mv.created_at.strftime("%Y-%m-%d %H:%M") if mv.created_at else "N/D"
            delta_str = f"+${mv.amount_delta:.2f}" if mv.amount_delta > 0 else (
                f"-${abs(mv.amount_delta):.2f}" if mv.amount_delta < 0 else "$0.00"
            )
            tag = "even" if idx % 2 == 0 else "odd"
            self.history_tree.insert(
                "",
                "end",
                tags=(tag,),
                values=(
                    ts,
                    mv.action_type.display_name,
                    delta_str,
                    f"${mv.previous_balance:.2f}",
                    f"${mv.new_balance:.2f}",
                    mv.note or "",
                ),
            )

    def _fill_one_month(self):
        if not self.selected_account:
            return
        amount = min(self.selected_account.monthly_payment, self.selected_account.remaining_balance)
        self.pay_amount_var.set(f"{amount:.2f}")

    def _fill_full_balance(self):
        if not self.selected_account:
            return
        self.pay_amount_var.set(f"{self.selected_account.remaining_balance:.2f}")

    def _register_payment(self):
        if not self.selected_account or self.selected_account.id is None:
            return
        try:
            amount = float(self.pay_amount_var.get().strip())
            note = self.move_note_var.get().strip() or None
            updated = self.credit_service.register_payment(self.selected_account.id, amount, note=note)
            self.pay_amount_var.set("")
            self.move_note_var.set("")
            self.refresh_accounts(keep_selected_id=updated.id)
            if self.on_credit_updated:
                self.on_credit_updated()
            messagebox.showinfo(
                "Abono Registrado",
                f"Abono de ${amount:.2f} MXN aplicado.\nNuevo saldo: ${updated.remaining_balance:.2f} MXN ({updated.status.display_name}).",
                parent=self,
            )
        except Exception as e:
            messagebox.showerror("Error en Abono", str(e), parent=self)

    def _apply_adjustment(self):
        if not self.selected_account or self.selected_account.id is None:
            return
        try:
            action = ADJUST_ACTION_MAP[self.adj_type_var.get()]
            amount = float(self.adj_amount_var.get().strip())
            note = self.move_note_var.get().strip() or None
            updated = self.credit_service.apply_adjustment(
                self.selected_account.id, action, amount, note=note
            )
            self.adj_amount_var.set("")
            self.move_note_var.set("")
            self.refresh_accounts(keep_selected_id=updated.id)
            if self.on_credit_updated:
                self.on_credit_updated()
            messagebox.showinfo(
                "Ajuste Aplicado",
                f"Movimiento registrado.\nSaldo actual: ${updated.remaining_balance:.2f} MXN.",
                parent=self,
            )
        except Exception as e:
            messagebox.showerror("Error en Ajuste", str(e), parent=self)
