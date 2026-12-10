"""Ventana modal para visualizar, copiar y descargar tickets de venta."""

import os
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

import config
from services.pos_service import POSService
from ui.theme import (
    BORDER_SUBTLE, FONT_BODY, FONT_MONO, FONT_TITLE,
    PRIMARY, SURFACE, SURFACE_ALT, TEXT_MUTED, TEXT_PRIMARY,
    create_flat_button,
)


def download_receipt_dialog(parent: tk.Misc, receipt_text: str, receipt_number: str) -> Optional[Path]:
    """Abre un selector de guardado y descarga el ticket como archivo .txt."""
    downloads_dir = Path.home() / "Downloads"
    initial_dir = str(downloads_dir if downloads_dir.exists() else config.RECEIPTS_DIR)

    selected_path = filedialog.asksaveasfilename(
        parent=parent,
        title=f"Descargar Ticket • {receipt_number}",
        initialdir=initial_dir,
        initialfile=f"Ticket_{receipt_number}.txt",
        defaultextension=".txt",
        filetypes=[("Archivo de texto (*.txt)", "*.txt"), ("Todos los archivos", "*.*")],
    )
    if not selected_path:
        return None

    saved_path = POSService.save_receipt_to_path(receipt_text, selected_path)
    messagebox.showinfo(
        "Ticket Descargado",
        f"El ticket {receipt_number} se descargó correctamente en:\n{saved_path}",
        parent=parent,
    )
    return saved_path


class ReceiptModal(tk.Toplevel):
    def __init__(self, parent: tk.Misc, receipt_text: str, receipt_number: str):
        super().__init__(parent)
        self.title(f"Ticket de Venta • {receipt_number}")
        self.geometry("680x740")
        self.minsize(580, 600)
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
        header.pack(side="top", fill="x")

        tk.Label(
            header,
            text=f"Venta Confirmada • {self.receipt_number}",
            font=FONT_TITLE,
            bg=SURFACE,
            fg=PRIMARY,
        ).pack(anchor="w")
        tk.Label(
            header,
            text=f"Copia local automática en receipts/{self.receipt_number}.txt",
            font=FONT_BODY,
            bg=SURFACE,
            fg=TEXT_MUTED,
        ).pack(anchor="w", pady=(2, 0))

        # Botonera inferior anclada abajo antes del visor expandible (seguro en HiDPI)
        btn_frame = tk.Frame(self, bg=SURFACE, padx=20, pady=14)
        btn_frame.pack(side="bottom", fill="x")

        self.download_btn = create_flat_button(
            btn_frame,
            text="Descargar Ticket",
            command=self._download_ticket,
            variant="accent",
        )
        self.download_btn.pack(side="left", padx=(0, 8))

        create_flat_button(
            btn_frame,
            text="Copiar Ticket",
            command=self._copy_to_clipboard,
            variant="secondary",
        ).pack(side="left", padx=(0, 8))

        create_flat_button(
            btn_frame,
            text="Abrir Carpeta",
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

        # Visor monoespaciado con borde fino
        text_wrap = tk.Frame(
            self,
            bg=SURFACE_ALT,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=2,
            pady=2,
        )
        text_wrap.pack(side="top", fill="both", expand=True, padx=20, pady=(0, 6))

        scrollbar = tk.Scrollbar(text_wrap, orient="vertical")
        self.text_widget = tk.Text(
            text_wrap,
            font=FONT_MONO,
            wrap="word",
            yscrollcommand=scrollbar.set,
            bg=SURFACE_ALT,
            fg=TEXT_PRIMARY,
            padx=18,
            pady=14,
            relief="flat",
            bd=0,
        )
        scrollbar.config(command=self.text_widget.yview)
        scrollbar.pack(side="right", fill="y")
        self.text_widget.pack(side="left", fill="both", expand=True)

        self.text_widget.insert("1.0", self.receipt_text)
        self.text_widget.config(state="disabled")

    def _download_ticket(self):
        try:
            download_receipt_dialog(self, self.receipt_text, self.receipt_number)
        except Exception as e:
            messagebox.showerror("Error al Descargar", str(e), parent=self)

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
