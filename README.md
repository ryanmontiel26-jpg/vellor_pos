# Vellor POS - Punto de Venta e Inventario
> Alta Perfumería, Decants por Mililitro (ml) y Calzado Exclusivo (por Talla).

Prototipo funcional y modular de escritorio para Punto de Venta (POS) y control de inventario, desarrollado en **Python 3** y **SQLite**, con interfaz gráfica de escritorio en alta resolución (HiDPI) y modo interactivo por consola.

---

## 1. Arquitectura del Proyecto (Separación de Responsabilidades)

```
vellor_pos/
├── config.py                 # Constantes del sistema, familias olfativas y reglas a meses
├── requirements.txt          # Dependencias (biblioteca estándar + matplotlib para analítica)
├── main.py                   # Punto de entrada principal (GUI HiDPI y flag --cli)
├── cli_demo.py               # Interfaz de línea de comandos y demostración automática
├── database/
│   ├── connection.py         # Conexiones SQLite y gestor de transacciones ACID
│   ├── schema.sql            # Esquema relacional con claves foráneas y restricciones CHECK
│   └── db_init.py            # Creación de tablas, migraciones seguras y catálogo inicial
├── models/
│   ├── product.py            # Modelos de dominio: Product, ProductType, FootwearSize
│   ├── discount.py           # Reglas de descuento: VOLUME_ML, BULK_UNITS, ORDER_PROMO
│   ├── sale.py               # CartItem, Sale, SaleItem, PaymentMethod
│   └── credit.py             # CreditAccount, CreditMovement, CreditStatus, CreditActionType
├── repositories/
│   ├── product_repository.py # Consultas, altas, edición de precios y reabastecimiento
│   ├── sales_repository.py   # Registro atómico de ventas, analítica y prevención de sobreventa
│   └── credit_repository.py  # Gestión de cuentas a crédito e historial de movimientos
├── services/
│   ├── pricing_service.py    # Descuentos por volumen, cupones y recargo +15% a meses
│   ├── inventory_service.py  # Validación de existencias, edición de precios y alertas
│   ├── pos_service.py        # Carrito, cobro, ajuste de texto y exportación de tickets
│   ├── credit_service.py     # Abonos, cargos/descuentos y auditoría de cuentas a crédito
│   └── reporting_service.py  # Métricas diarias, datos de gráficas y exportación a CSV
├── ui/
│   ├── theme.py              # Soporte HiDPI para Windows, paleta minimalista y tarjetas limpias
│   ├── receipt_modal.py      # Vista previa, copiado y descarga de tickets (.txt)
│   ├── pos_view.py           # Pestaña Punto de Venta: productos, familia olfativa, carrito y cobro
│   ├── inventory_view.py     # Pestaña Inventario: altas, edición de precios y reabastecimiento
│   ├── credit_view.py        # Pestaña Créditos y Abonos con historial de movimientos
│   ├── reports_view.py       # Pestaña Analítica (matplotlib), historial y descarga de tickets
│   └── app.py                # Ventana principal con navegación sincronizada
├── tests/
│   ├── test_inventory_atomic.py      # Deducción atómica, edición de precios y rollback
│   ├── test_pricing_discounts.py     # Niveles de decants, calzado y cupones
│   ├── test_payment_installments.py  # Pago a meses (> $500 MXN, +15%, máx. 3 meses)
│   ├── test_credit_and_analytics.py  # Créditos con auditoría, familia olfativa y analítica
│   ├── test_pos_flow.py              # Flujo de venta, ajuste de texto y descarga de tickets
│   └── test_reporting.py             # Resumen diario y exportación CSV
└── receipts/                 # Carpeta de salida para tickets (.txt) y reportes (.csv)
```

---

## 2. Modelos de Negocio Soportados

1. **Perfumes Sellados (Unidades):**
   - Control por botellas enteras (ej. *Creed Aventus 100ml EDP* — $340.00).
2. **Decants de Fragancia (Mililitros):**
   - Descuento exacto en mililitros de la botella madre (ej. *Baccarat Rouge 540 Decant* — $5.50/ml).
   - **Descuentos automáticos por volumen:**
     - **10 ml o más:** 10% de descuento.
     - **20 ml o más:** 15% de descuento.
3. **Calzado / Sneakers (por Talla):**
   - Inventario independiente por talla (`US 8.5`, `US 9.0`, `US 9.5`, `US 10.0`, etc.).
   - **Descuento por volumen:** 5% de descuento al llevar 2 o más pares.
4. **Cupones Promocionales de Orden:**
   - `VELLOR10`: 10% de descuento adicional sobre la venta.
   - `WELCOME20`: $20.00 de descuento fijo.
5. **Métodos de Pago y Plan a Meses (`A meses`):**
   - Métodos soportados en caja: **Efectivo** (`CASH`), **Tarjeta** (`CARD`), **Transferencia** (`TRANSFER`) y **A meses** (`INSTALLMENTS`).
   - **Regla de compra mínima:** El pago a meses solo se habilita para compras estrictamente mayores a **$500.00 MXN**.
   - **Plazo máximo:** **1, 2 o 3 meses**.
   - **Recargo automático (+15%):** Al elegir pago a meses se suma automáticamente un recargo del 15% sobre el total base y se calcula la mensualidad exacta en el ticket y en SQLite.
6. **Familias Olfativas, Edición de Precios, Créditos y Analítica:**
   - **Familias olfativas:** Filtrado y registro por familia olfativa (*Amaderada*, *Ámbar / Oriental*, *Fresca / Cítrica*, *Gourmand*, *Floral*, *Cuero*, etc., o *N/A* en calzado).
   - **Edición de precios:** Sub-pestaña dedicada en **Inventario y Altas** con validación numérica y actualización inmediata en el POS sin alterar ventas pasadas.
   - **Créditos y Abonos:** Seguimiento de cuentas activas y liquidadas, abonos parciales/totales, ajustes con validación no negativa e historial de movimientos.
   - **Analítica (`matplotlib`) y Descarga de Tickets:** Gráficas embebidas (ingresos por día, top productos, métodos de pago) y descarga de tickets `.txt` tanto al momento de cobrar como desde el historial de ventas.

---

## 3. Seguridad Transaccional en SQLite

Las ventas se ejecutan dentro de `BEGIN IMMEDIATE TRANSACTION` aplicando descuentos de inventario condicionales directamente en SQL:

```sql
-- Botellas selladas:
UPDATE products SET stock_units = stock_units - ? WHERE id = ? AND stock_units >= ?;

-- Decants (ml):
UPDATE products SET stock_ml = stock_ml - ? WHERE id = ? AND stock_ml >= ?;

-- Calzado por talla:
UPDATE footwear_sizes SET stock = stock - ? WHERE product_id = ? AND size = ? AND stock >= ?;
```

Si cualquier artículo no cuenta con existencias suficientes (`cursor.rowcount == 0`), se lanza `InsufficientStockError` y se ejecuta `conn.rollback()` de inmediato, evitando saldos negativos o ventas parciales.

---

## 4. Cómo Ejecutar en Visual Studio Code

### Abrir el proyecto
```powershell
code .
```

### Iniciar Interfaz Gráfica de Escritorio (Alta Resolución HiDPI)
Presiona **`F5`** (o **`Ctrl + Shift + B`**) en VS Code, o ejecuta en terminal:
```powershell
python main.py
```

### Iniciar en Modo Consola Interactiva (CLI)
```powershell
python main.py --cli
```

### Ejecutar Suite de Pruebas Unitarias
```powershell
python -m unittest discover tests -v
```
