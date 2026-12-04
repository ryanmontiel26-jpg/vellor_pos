"""Vellor POS - Sistema de Punto de Venta e Inventario para Perfumería y Calzado.

Punto de entrada principal para iniciar la aplicación de escritorio o el modo CLI.
"""

import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from database.db_init import init_database
from ui.theme import enable_high_dpi
from ui.app import VellorApp
from cli_demo import run_cli_demo
import config


def main():
    parser = argparse.ArgumentParser(description="Vellor POS - Punto de Venta de Perfumería y Calzado")
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Inicia el sistema en modo consola interactiva en lugar de la interfaz gráfica.",
    )
    args = parser.parse_args()

    # Inicializar esquema SQLite y catálogo base si es la primera ejecución
    init_database(seed_sample_data=True)

    if args.cli:
        print("Iniciando Vellor POS en modo consola (CLI)...")
        run_cli_demo()
    else:
        enable_high_dpi()
        print(f"Iniciando Vellor POS Interfaz de Escritorio (BD: {config.DATABASE_PATH})...")
        app = VellorApp()
        app.mainloop()


if __name__ == "__main__":
    main()
