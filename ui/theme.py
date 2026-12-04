"""Tema visual, soporte HiDPI en Windows y componentes limpios para Vellor POS."""

import sys
import tkinter as tk
from tkinter import ttk

# Paleta Minimalista de Boutique (Alto Contraste y Superficies Limpias)
BG_APP = "#F1F5F9"            # Fondo general gris pizarra muy suave
BG_HEADER = "#0F172A"         # Barra superior negro obsidiana
SURFACE = "#FFFFFF"           # Tarjetas blancas elevadas
SURFACE_ALT = "#F8FAFC"       # Filas alternas / áreas secundarias
BORDER_SUBTLE = "#E2E8F0"     # Borde fino 1px
BORDER_FOCUS = "#0F766E"      # Borde activo

TEXT_PRIMARY = "#0F172A"      # Texto principal oscuro
TEXT_SECONDARY = "#475569"    # Texto secundario
TEXT_MUTED = "#64748B"        # Texto atenuado

PRIMARY = "#0F766E"           # Verde esmeralda boutique
PRIMARY_HOVER = "#115E59"
ACCENT_GOLD = "#B45309"       # Ámbar / Dorado sutil
DANGER = "#BE123C"            # Rojo carmesí elegante
DANGER_BG = "#FFF1F2"
SUCCESS = "#15803D"           # Verde éxito
SUCCESS_BG = "#F0FDF4"
WHITE = "#FFFFFF"

# Tipografía limpia (Segoe UI + Consolas)
FONT_BRAND = ("Segoe UI Semibold", 16)
FONT_TITLE = ("Segoe UI Semibold", 13)
FONT_SUBTITLE = ("Segoe UI Semibold", 11)
FONT_BODY = ("Segoe UI", 10)
FONT_BODY_BOLD = ("Segoe UI Semibold", 10)
FONT_SMALL = ("Segoe UI", 9)
FONT_SMALL_BOLD = ("Segoe UI Semibold", 9)
FONT_KPI = ("Segoe UI Semibold", 18)
FONT_LARGE_TOTAL = ("Segoe UI Semibold", 20)
FONT_MONO = ("Consolas", 10)


def enable_high_dpi() -> None:
    """Activa DPI Awareness en Windows para evitar borrosidad en pantallas HD/2K/4K."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-Monitor V2 / Aware
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def apply_custom_theme(root: tk.Tk) -> None:
    """Configura escalado HiDPI y estilos ttk limpios y modernos."""
    try:
        dpi = root.winfo_fpixels("1i")
        if dpi > 0:
            root.tk.call("tk", "scaling", dpi / 72.0)
    except Exception:
        pass

    root.configure(bg=BG_APP)
    style = ttk.Style(root)

    if "clam" in style.theme_names():
        style.theme_use("clam")

    # Contenedores generales
    style.configure("TFrame", background=BG_APP)
    style.configure("Card.TFrame", background=SURFACE)
    style.configure("Header.TFrame", background=BG_HEADER)

    # Etiquetas
    style.configure("TLabel", background=BG_APP, font=FONT_BODY, foreground=TEXT_PRIMARY)
    style.configure("Card.TLabel", background=SURFACE, font=FONT_BODY, foreground=TEXT_PRIMARY)
    style.configure("CardMuted.TLabel", background=SURFACE, font=FONT_SMALL, foreground=TEXT_MUTED)
    style.configure("CardTitle.TLabel", background=SURFACE, font=FONT_TITLE, foreground=TEXT_PRIMARY)
    style.configure("CardSub.TLabel", background=SURFACE, font=FONT_SUBTITLE, foreground=PRIMARY)
    style.configure("Muted.TLabel", background=BG_APP, font=FONT_SMALL, foreground=TEXT_MUTED)

    # Entradas y Combobox más estilizados
    style.configure(
        "TEntry",
        fieldbackground=SURFACE,
        background=SURFACE,
        foreground=TEXT_PRIMARY,
        bordercolor=BORDER_SUBTLE,
        lightcolor=BORDER_SUBTLE,
        darkcolor=BORDER_SUBTLE,
        padding=(8, 6),
        font=FONT_BODY,
    )
    style.configure(
        "TCombobox",
        fieldbackground=SURFACE,
        background=SURFACE,
        foreground=TEXT_PRIMARY,
        bordercolor=BORDER_SUBTLE,
        arrowsize=14,
        padding=(8, 6),
        font=FONT_BODY,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", SURFACE)],
        selectbackground=[("readonly", SURFACE)],
        selectforeground=[("readonly", TEXT_PRIMARY)],
    )
    style.configure(
        "TSpinbox",
        fieldbackground=SURFACE,
        background=SURFACE,
        foreground=TEXT_PRIMARY,
        bordercolor=BORDER_SUBTLE,
        padding=(6, 5),
        font=FONT_BODY,
    )

    # Botones ttk sutiles (secundarios)
    style.configure(
        "Secondary.TButton",
        font=FONT_SMALL_BOLD,
        background=SURFACE,
        foreground=TEXT_PRIMARY,
        bordercolor=BORDER_SUBTLE,
        lightcolor=SURFACE,
        darkcolor=SURFACE,
        padding=(12, 7),
    )
    style.map(
        "Secondary.TButton",
        background=[("active", BG_APP), ("pressed", BORDER_SUBTLE)],
    )

    # Tablas Treeview limpias con mayor altura de fila
    style.configure(
        "Treeview",
        font=FONT_BODY,
        rowheight=32,
        background=SURFACE,
        fieldbackground=SURFACE,
        foreground=TEXT_PRIMARY,
        borderwidth=0,
        relief="flat",
    )
    style.configure(
        "Treeview.Heading",
        font=FONT_SMALL_BOLD,
        background=SURFACE_ALT,
        foreground=TEXT_SECONDARY,
        bordercolor=BORDER_SUBTLE,
        relief="flat",
        padding=(10, 8),
    )
    style.map("Treeview.Heading", background=[("active", BORDER_SUBTLE)])
    style.map(
        "Treeview",
        background=[("selected", PRIMARY)],
        foreground=[("selected", WHITE)],
    )

    # Pestañas (Notebook) limpias
    style.configure("TNotebook", background=BG_APP, borderwidth=0, tabmargins=[0, 0, 0, 0])
    style.configure(
        "TNotebook.Tab",
        font=FONT_BODY_BOLD,
        padding=(20, 10),
        background="#E2E8F0",
        foreground=TEXT_SECONDARY,
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", SURFACE), ("active", "#CBD5E1")],
        foreground=[("selected", PRIMARY), ("active", TEXT_PRIMARY)],
    )

    # Scrollbars discretos
    style.configure("Vertical.TScrollbar", background=BORDER_SUBTLE, troughcolor=SURFACE_ALT, borderwidth=0, arrowsize=12)


def create_card(parent: tk.Misc, padding: int = 14) -> tk.Frame:
    """Crea una tarjeta blanca plana con borde sutil de 1px."""
    outer = tk.Frame(
        parent,
        bg=SURFACE,
        highlightbackground=BORDER_SUBTLE,
        highlightthickness=1,
        bd=0,
    )
    if padding > 0:
        inner = tk.Frame(outer, bg=SURFACE, padx=padding, pady=padding)
        inner.pack(fill="both", expand=True)
        outer.body = inner  # type: ignore[attr-defined]
    else:
        outer.body = outer  # type: ignore[attr-defined]
    return outer


def create_flat_button(
    parent: tk.Misc,
    text: str,
    command,
    variant: str = "primary",
    padx: int = 16,
    pady: int = 8,
    font=FONT_BODY_BOLD,
) -> tk.Button:
    """Crea un botón plano moderno sin bordes 3D."""
    palette = {
        "primary": (PRIMARY, WHITE, PRIMARY_HOVER),
        "secondary": (SURFACE_ALT, TEXT_PRIMARY, BORDER_SUBTLE),
        "danger": (DANGER_BG, DANGER, "#FFE4E6"),
        "accent": (ACCENT_GOLD, WHITE, "#92400E"),
    }
    bg, fg, active_bg = palette.get(variant, palette["primary"])
    btn = tk.Button(
        parent,
        text=text,
        command=command,
        bg=bg,
        fg=fg,
        activebackground=active_bg,
        activeforeground=fg,
        disabledforeground="#94A3B8",
        font=font,
        relief="flat",
        bd=0,
        padx=padx,
        pady=pady,
        cursor="hand2",
        highlightthickness=1 if variant == "secondary" else 0,
        highlightbackground=BORDER_SUBTLE,
    )
    return btn
