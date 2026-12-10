"""Vellor POS - Interfaz de Línea de Comandos Interactiva (Demo CLI).

Permite probar todo el flujo del sistema directamente desde la terminal.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from database.db_init import init_database
from repositories.product_repository import ProductRepository
from repositories.sales_repository import SalesRepository, InsufficientStockError
from services.pricing_service import PricingService
from services.inventory_service import InventoryService
from services.pos_service import POSService
from services.reporting_service import ReportingService
from models.product import ProductType
from models.sale import PaymentMethod


def print_banner():
    print("""
============================================================
              V E L L O R   P O S   S Y S T E M
        Alta Perfumería • Decants (ml) • Calzado
============================================================
""")


def display_catalog(inventory_service: InventoryService):
    print("\n--- CATÁLOGO DE INVENTARIO ACTUAL ---")
    products = inventory_service.get_catalog()
    print(f"{'ID':<4} {'SKU':<16} {'Marca':<18} {'Producto':<34} {'Familia Olfativa':<18} {'Categoría':<16} {'Precio':<10} {'Existencias'}")
    print("-" * 140)
    for p in products:
        stock_str = p.stock_summary
        if p.is_low_stock():
            stock_str += " [STOCK BAJO]"
        print(
            f"{p.id:<4} {p.sku:<16} {p.brand:<18} {p.name:<34} {p.olfactory_family:<18} "
            f"{p.category.display_name:<16} {p.formatted_price:<10} {stock_str}"
        )
    print("-" * 140)


def run_cli_demo():
    init_database(seed_sample_data=True)

    product_repo = ProductRepository()
    sales_repo = SalesRepository()
    pricing_service = PricingService(product_repo.get_discount_rules())
    inventory_service = InventoryService(product_repo)
    pos_service = POSService(product_repo, sales_repo, pricing_service, inventory_service)
    reporting_service = ReportingService(sales_repo)

    print_banner()

    while True:
        print("\nMENÚ PRINCIPAL:")
        print("  [1] Ver Catálogo de Inventario")
        print("  [2] Agregar Artículo al Carrito")
        print("  [3] Ver Carrito y Totales")
        print("  [4] Aplicar Cupón Promocional (ej. VELLOR10 o WELCOME20)")
        print("  [5] Confirmar Venta / Cobrar")
        print("  [6] Reabastecer Productos")
        print("  [7] Corte Diario y Resumen de Ventas")
        print("  [8] Ejecutar Demostración Automática")
        print("  [0] Salir")

        choice = input("\nElige una opción: ").strip()

        if choice == "1":
            display_catalog(inventory_service)

        elif choice == "2":
            display_catalog(inventory_service)
            p_id_str = input("\nIngresa el ID del producto: ").strip()
            if not p_id_str.isdigit():
                print("ID de producto inválido.")
                continue
            product = inventory_service.get_product(int(p_id_str))
            if not product:
                print("Producto no encontrado.")
                continue

            size = None
            if product.category == ProductType.FOOTWEAR:
                print("\nTallas disponibles:")
                for s in product.sizes:
                    print(f"  - {s.size} ({s.stock} pares disponibles)")
                size = input("Ingresa la talla (ej. US 9.5): ").strip()

            if product.category == ProductType.FRAGRANCE_DECANT:
                qty_str = input(f"Mililitros a extraer (Disponibles: {product.stock_ml:.1f} ml): ").strip()
            else:
                qty_str = input("Cantidad / unidades: ").strip()

            try:
                qty = float(qty_str)
            except ValueError:
                print("Cantidad inválida.")
                continue

            ok, msg = pos_service.add_to_cart(product, qty, selected_size=size)
            print(f"[{'ÉXITO' if ok else 'ERROR'}] {msg}")

        elif choice == "3":
            if not pos_service.cart:
                print("\nEl carrito está vacío.")
            else:
                print("\n--- CARRITO DE COMPRA ACTUAL ---")
                for i, item in enumerate(pos_service.cart, start=1):
                    disc_str = f" (-${item.line_discount:.2f} desc. volumen)" if item.line_discount > 0 else ""
                    print(f"  {i}. {item.product.name} | {item.variant_info} | Cant: {item.quantity} | Importe: ${item.line_total:.2f}{disc_str}")
                subtotal, discount, final_total = pos_service.get_totals()
                print("-" * 50)
                print(f"  Subtotal:        ${subtotal:.2f}")
                if discount > 0:
                    promo_tag = f" (cupón: {pos_service.active_promo.promo_code})" if pos_service.active_promo else ""
                    print(f"  Descuentos:     -${discount:.2f}{promo_tag}")
                print(f"  TOTAL A PAGAR:   ${final_total:.2f}")

        elif choice == "4":
            code = input("Ingresa el código promocional (ej. VELLOR10, WELCOME20): ").strip()
            ok, msg = pos_service.apply_promo_code(code)
            print(f"[{'ÉXITO' if ok else 'ERROR'}] {msg}")

        elif choice == "5":
            if not pos_service.cart:
                print("\nEl carrito está vacío.")
                continue
            subtotal, discount, base_total = pos_service.get_totals()
            eligible = pos_service.is_installments_eligible()
            print(f"\nTotal Base a Pagar: ${base_total:.2f} MXN")
            if eligible:
                print("Método de pago: [1] TARJETA  [2] EFECTIVO  [3] TRANSFERENCIA  [4] A MESES (+15%, máx. 3 meses)")
                pm_choice = input("Opción (1-4): ").strip()
            else:
                print("Método de pago: [1] TARJETA  [2] EFECTIVO  [3] TRANSFERENCIA  (A meses requiere > $500.00 MXN)")
                pm_choice = input("Opción (1-3): ").strip()

            pm_map = {
                "1": PaymentMethod.CARD,
                "2": PaymentMethod.CASH,
                "3": PaymentMethod.TRANSFER,
                "4": PaymentMethod.INSTALLMENTS,
            }
            payment_method = pm_map.get(pm_choice, PaymentMethod.CARD)

            installment_months = None
            if payment_method == PaymentMethod.INSTALLMENTS:
                if not eligible:
                    print("\n[ERROR] El pago a meses solo aplica en compras mayores a $500.00 MXN.")
                    continue
                m_str = input("Elige el plazo en meses (1, 2 o 3): ").strip()
                if not m_str.isdigit() or not (1 <= int(m_str) <= 3):
                    print("\n[ERROR] Plazo inválido. Debe ser 1, 2 o 3 meses.")
                    continue
                installment_months = int(m_str)
                preview = pos_service.get_payment_breakdown(PaymentMethod.INSTALLMENTS, installment_months)
                print(
                    f"  -> Recargo (+15%): +${preview['surcharge_total']:.2f} | "
                    f"Total Final: ${preview['final_total']:.2f} MXN "
                    f"({installment_months}x ${preview['monthly_payment']:.2f}/mes)"
                )

            notes = input("Notas / Nombre del cliente (opcional): ").strip()

            try:
                sale = pos_service.checkout(
                    payment_method,
                    notes=notes or None,
                    installment_months=installment_months,
                )
                print("\n================= VENTA CONFIRMADA =================")
                print(pos_service.format_receipt_text(sale))
                print(f"\nTicket guardado en: receipts/{sale.receipt_number}.txt")
            except InsufficientStockError as e:
                print(f"\n[VENTA RECHAZADA - TRANSACCIÓN REVERTIDA]\n{e}")
            except Exception as e:
                print(f"\n[ERROR] {e}")

        elif choice == "6":
            display_catalog(inventory_service)
            p_id_str = input("\nIngresa el ID del producto a reabastecer: ").strip()
            if not p_id_str.isdigit():
                print("ID inválido.")
                continue
            product = inventory_service.get_product(int(p_id_str))
            if not product:
                print("Producto no encontrado.")
                continue

            size = None
            if product.category == ProductType.FOOTWEAR:
                size = input("Talla a reabastecer (ej. US 9.5): ").strip()
                qty_str = input("Pares a agregar: ").strip()
            elif product.category == ProductType.FRAGRANCE_DECANT:
                qty_str = input("Mililitros a agregar a la botella madre: ").strip()
            else:
                qty_str = input("Botellas selladas a agregar: ").strip()

            try:
                qty = float(qty_str)
                inventory_service.restock(product.id, qty, size=size)
                print("[ÉXITO] Reabastecimiento completado.")
            except Exception as e:
                print(f"[ERROR] {e}")

        elif choice == "7":
            summary = reporting_service.get_daily_summary()
            print(reporting_service.format_daily_summary_text(summary))
            csv_path = reporting_service.export_sales_csv()
            print(f"\nReporte CSV exportado en: {csv_path}")

        elif choice == "8":
            run_automated_walkthrough(pos_service, inventory_service, reporting_service)

        elif choice == "0":
            print("\nCerrando Vellor POS. ¡Hasta pronto!")
            break


def run_automated_walkthrough(pos_service, inventory_service, reporting_service):
    """Ejecuta una demostración automática completa de todos los flujos de negocio."""
    print("\n>>> INICIANDO DEMOSTRACIÓN AUTOMÁTICA <<<\n")

    p_sealed = inventory_service.product_repo.get_product_by_sku("FRAG-SELL-01")
    print(f"1. Agregando 1x Perfume Sellado: {p_sealed.name} ($340.00)...")
    pos_service.add_to_cart(p_sealed, 1)

    p_decant = inventory_service.product_repo.get_product_by_sku("DEC-ROUGE-540")
    print(f"2. Agregando 10.0 ml Decant: {p_decant.name} ($5.50/ml -> activa 10% desc. volumen)...")
    pos_service.add_to_cart(p_decant, 10.0)

    p_shoe = inventory_service.product_repo.get_product_by_sku("CALZ-DUNK-PANDA")
    print(f"3. Agregando 1x Par de Calzado: {p_shoe.name} (Talla US 9.5, $125.00)...")
    pos_service.add_to_cart(p_shoe, 1, selected_size="US 9.5")

    print("4. Aplicando Cupón VIP 'VELLOR10' (10% de descuento)...")
    pos_service.apply_promo_code("VELLOR10")

    subtotal, discount, total = pos_service.get_totals()
    print(f"   Totales -> Subtotal: ${subtotal:.2f} | Descuentos: -${discount:.2f} | Total Final: ${total:.2f}")

    print("5. Confirmando venta con TARJETA...")
    sale = pos_service.checkout(PaymentMethod.CARD, notes="Demostración Automática")
    print(f"   Venta registrada con folio: {sale.receipt_number}")
    print("\n   Vista previa del ticket generado:")
    print(pos_service.format_receipt_text(sale))

    print("\n6. Consultando Corte Diario actualizado:")
    summary = reporting_service.get_daily_summary()
    print(reporting_service.format_daily_summary_text(summary))
    print("\n>>> DEMOSTRACIÓN COMPLETADA CON ÉXITO <<<\n")


if __name__ == "__main__":
    run_cli_demo()
