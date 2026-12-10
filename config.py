"""Vellor POS - Configuración y Constantes del Sistema."""

from pathlib import Path

# Rutas del Sistema
BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "vellor.db"
RECEIPTS_DIR = BASE_DIR / "receipts"
RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)

# Identidad de la Boutique
STORE_NAME = "Vellor • Alta Perfumería y Calzado"
STORE_SLOGAN = "Aromas de Nicho • Decants • Sneakers Exclusivos"
STORE_ADDRESS = "Av. Masaryk 104, Local 300"
STORE_PHONE = "+52 (55) 8355-5671"
STORE_CURRENCY = "MXN"

# Reglas de Pago a Meses (Financiamiento)
INSTALLMENT_MIN_AMOUNT_MXN = 500.0  # Solo compras estrictamente mayores a $500.00 MXN
INSTALLMENT_SURCHARGE_RATE = 0.15   # Recargo automático del 15%
INSTALLMENT_MAX_MONTHS = 3          # Máximo 3 meses (1, 2 o 3)

# Familias Olfativas predeterminadas (permite también valores personalizados)
OLFACTORY_FAMILIES = [
    "Amaderada",
    "Ámbar / Oriental",
    "Fresca / Cítrica",
    "Aromática",
    "Gourmand",
    "Floral",
    "Cuero",
    "Acuática",
    "Especiada",
    "N/A",
]

# Umbrales para Alertas de Stock Bajo
LOW_STOCK_THRESHOLD_UNITS = 2       # Botellas selladas
LOW_STOCK_THRESHOLD_ML = 15.0       # Mililitros restantes en botella madre
LOW_STOCK_THRESHOLD_FOOTWEAR = 1    # Pares restantes por talla
