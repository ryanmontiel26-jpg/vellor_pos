"""Ventana modal para visualizar y exportar el ticket de venta."""

import os
import subprocess
import tkinter as tk
from tkinter import messagebox
import config
from ui.theme import (
    BORDER_SUBTLE, FONT_BODY, FONT_MONO, FONT_TITLE,
    PRIMARY, SURFACE, SURFACE_ALT, TEXT_MUTED, TEXT_PRIMARY,
    create_flat_button,
)


class ReceiptModal(tk.Toplevel):
    def __init__(self, parent: tk.Misc, receipt_text: str, receipt_number: str):
        super().__init__(parent)
        self.title(f"Ticket de Venta • {receipt_number}")
        self.geometry("620x700")
        self.minsize(540, 580)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        self.receipt_text = receipt_text
        self.receipt_number = receipt_number

        self._build_ui()
        self._center_window(parent.winfo_toplevel())

    def _center_window(self, parent: tk.Misc):
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _build_ui(self):
        self.configure(bg=SURFACE)

        # Encabezado limpio
        header = tk.Frame(self, bg=SURFACE, padx=20, pady=16)
        header.pack(fill="x")

        tk.Label(
            header,
            text=f"Venta Confirmada • {self.receipt_number}",
            font=FONT_TITLE,
            bg=SURFACE,
            fg=PRIMARY,
        ).pack(anchor="w")
        tk.Label(
            header,
            text=f"Ticket guardado en receipts/{self.receipt_number}.txt",
            font=FONT_BODY,
            bg=SURFACE,
            fg=TEXT_MUTED,
        ).pack(anchor="w", pady=(2, 0))

        # Visor monoespaciado con borde fino
        text_wrap = tk.Frame(
            self,
            bg=SURFACE_ALT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=2,
            pady=2,
        )
        text_wrap.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        scrollbar = tk.Scrollbar(text_wrap, orient="vertical")
        self.text_widget = tk.Text(
            text_wrap,
            font=FONT_MONO,
            wrap="none",
            yscrollcommand=scrollbar.set,
            bg=SURFACE_ALT,
            fg=TEXT_PRIMARY,
            padx=16,
            pady=14,
            relief="flat",
            bd=0,
        )
        scrollbar.config(command=self.text_widget.yview)
        scrollbar.pack(side="right", fill="y")
        self.text_widget.pack(side="left", fill="both", expand=True)

        self.text_widget.insert("1.0", self.receipt_text)
        self.text_widget.config(state="disabled")

        # Botonera inferior
        btn_frame = tk.Frame(self, bg=SURFACE, padx=20, pady=14)
        btn_frame.pack(fill="x")

        create_flat_button(
            btn_frame,
            text="Copiar Ticket",
            command=self._copy_to_clipboard,
            variant="secondary",
        ).pack(side="left", padx=(0, 8))

        create_flat_button(
            btn_frame,
            text="Abrir Carpeta de Tickets",
            command=self._open_receipts_folder,
            variant="secondary",
        ).pack(side="left")

        create_flat_button(
            btn_frame,
            text="Cerrar",
            command=self.destroy,
            variant="primary",
            padx=24,
        ).pack(side="right")

    def _copy_to_clipboard(self):
        self.clipboard_clear()
        self.clipboard_append(self.receipt_text)
        messagebox.showinfo("Copiado", "El texto del ticket se copió al portapapeles.", parent=self)

    def _open_receipts_folder(self):
        folder = str(config.RECEIPTS_DIR)
        try:
            if os.name == "nt":
                os.startfile(folder)
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir la carpeta de tickets: {e}", parent=self)
