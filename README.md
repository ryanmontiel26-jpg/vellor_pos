# Vellor POS - Punto de Venta e Inventario
> Alta Perfumería, Decants por Mililitro (ml) y Calzado Exclusivo (por Talla).

Prototipo funcional y modular de escritorio para Punto de Venta (POS) y control de inventario, desarrollado en **Python 3** y **SQLite**, con interfaz gráfica de escritorio en alta resolución (HiDPI) y modo interactivo por consola.

---

## 1. Arquitectura del Proyecto (Separación de Responsabilidades)

```
vellor_pos/
├── config.py                 # Constantes del sistema, datos de sucursal y umbrales de stock
├── requirements.txt          # Dependencias (100% biblioteca estándar de Python 3.10+)
├── main.py                   # Punto de entrada principal (GUI HiDPI y flag --cli)
├── cli_demo.py               # Interfaz de línea de comandos y demostración automática
├── database/
│   ├── connection.py         # Conexiones SQLite y gestor de transacciones ACID
│   ├── schema.sql            # Esquema relacional con claves foráneas y restricciones CHECK
│   └── db_init.py            # Creación de tablas y carga inicial de catálogo
├── models/
│   ├── product.py            # Modelos de dominio: Product, ProductType, FootwearSize
│   ├── discount.py           # Reglas de descuento: VOLUME_ML, BULK_UNITS, ORDER_PROMO
│   └── sale.py               # CartItem, Sale, SaleItem, PaymentMethod
├── repositories/
│   ├── product_repository.py # Consultas, altas, verificación y reabastecimiento
│   └── sales_repository.py   # Registro atómico de ventas, prevención de sobreventa y corte
├── services/
│   ├── pricing_service.py    # Descuentos por volumen, multi-par y cupones promocionales
│   ├── inventory_service.py  # Validación de existencias en vivo y alertas de stock bajo
│   ├── pos_service.py        # Gestión de carrito, cobro y generación de tickets
│   └── reporting_service.py  # Métricas diarias y exportación a CSV
├── ui/
│   ├── theme.py              # Soporte HiDPI para Windows, paleta minimalista y tarjetas limpias
│   ├── receipt_modal.py      # Ventana modal con vista previa del ticket
│   ├── pos_view.py           # Pestaña Punto de Venta: catálogo, variantes, carrito y cobro
│   ├── inventory_view.py     # Pestaña Inventario: existencias, alertas, alta y reabastecimiento
│   ├── reports_view.py       # Pestaña Corte Diario: KPIs, historial y exportación CSV
│   └── app.py                # Ventana principal con navegación sincronizada
├── tests/
│   ├── test_inventory_atomic.py   # Deducción atómica, bloqueos y rollback automático
│   ├── test_pricing_discounts.py  # Niveles de decants, calzado y cupones
│   ├── test_pos_flow.py           # Flujo completo de venta, validaciones y ticket
│   └── test_reporting.py          # Resumen diario y exportación CSV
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
