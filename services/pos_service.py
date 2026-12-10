"""Servicio POS: gestión del carrito, transacciones de cobro y generación de tickets."""

import random
import textwrap
from datetime import datetime
from typing import List, Optional, Tuple, Union
from pathlib import Path

import config
from models.product import Product, ProductType
from models.discount import DiscountRule
from models.sale import CartItem, PaymentMethod, Sale
from repositories.product_repository import ProductRepository
from repositories.sales_repository import SalesRepository
from services.inventory_service import InventoryService
from services.pricing_service import PricingService


class POSService:
    def __init__(
        self,
        product_repo: ProductRepository,
        sales_repo: SalesRepository,
        pricing_service: PricingService,
        inventory_service: InventoryService,
    ):
        self.product_repo = product_repo
        self.sales_repo = sales_repo
        self.pricing_service = pricing_service
        self.inventory_service = inventory_service

        self.cart: List[CartItem] = []
        self.active_promo: Optional[DiscountRule] = None

    def add_to_cart(
        self,
        product: Product,
        quantity: float,
        selected_size: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Agrega o actualiza un artículo en el carrito validando su inventario."""
        if quantity <= 0:
            return False, "La cantidad debe ser mayor que cero."

        if product.category == ProductType.FRAGRANCE_DECANT:
            variant_info = f"Decant {quantity:.1f} ml"
        elif product.category == ProductType.FOOTWEAR:
            if not selected_size:
                return False, f"Por favor selecciona una talla para '{product.name}'."
            variant_info = f"Talla {selected_size}"
        else:
            variant_info = "Botella Sellada"

        existing_index = None
        for i, item in enumerate(self.cart):
            if item.product.id == product.id and item.selected_size == selected_size:
                existing_index = i
                break

        total_needed_qty = quantity
        if existing_index is not None:
            total_needed_qty += self.cart[existing_index].quantity

        is_avail, error_msg = self.inventory_service.check_item_availability(
            product, total_needed_qty, selected_size
        )
        if not is_avail:
            return False, error_msg

        if existing_index is not None:
            self.cart[existing_index].quantity = total_needed_qty
            if product.category == ProductType.FRAGRANCE_DECANT:
                self.cart[existing_index].variant_info = f"Decant {total_needed_qty:.1f} ml"
        else:
            new_item = CartItem(
                product=product,
                variant_info=variant_info,
                quantity=quantity,
                unit_price=product.unit_price,
                selected_size=selected_size,
            )
            self.cart.append(new_item)

        self.pricing_service.calculate_totals(self.cart, self.active_promo)
        return True, "Artículo agregado al carrito."

    def update_quantity(self, index: int, new_quantity: float) -> Tuple[bool, str]:
        """Actualiza la cantidad de un artículo del carrito."""
        if index < 0 or index >= len(self.cart):
            return False, "Índice de carrito inválido."

        if new_quantity <= 0:
            self.cart.pop(index)
            self.pricing_service.calculate_totals(self.cart, self.active_promo)
            return True, "Artículo eliminado del carrito."

        item = self.cart[index]
        is_avail, error_msg = self.inventory_service.check_item_availability(
            item.product, new_quantity, item.selected_size
        )
        if not is_avail:
            return False, error_msg

        item.quantity = new_quantity
        if item.product.category == ProductType.FRAGRANCE_DECANT:
            item.variant_info = f"Decant {new_quantity:.1f} ml"

        self.pricing_service.calculate_totals(self.cart, self.active_promo)
        return True, "Cantidad actualizada."

    def remove_from_cart(self, index: int) -> bool:
        """Elimina un artículo del carrito por su índice."""
        if 0 <= index < len(self.cart):
            self.cart.pop(index)
            self.pricing_service.calculate_totals(self.cart, self.active_promo)
            return True
        return False

    def clear_cart(self) -> None:
        """Vacía el carrito actual y limpia el código promocional."""
        self.cart.clear()
        self.active_promo = None

    def apply_promo_code(self, promo_code: str) -> Tuple[bool, str]:
        """Aplica un código promocional si es válido en la base de datos."""
        rule = self.product_repo.get_discount_by_promo(promo_code)
        if not rule:
            return False, f"El código '{promo_code}' no es válido o ha expirado."

        self.active_promo = rule
        self.pricing_service.calculate_totals(self.cart, self.active_promo)
        desc = f"{rule.discount_pct:.0f}% de desc." if rule.discount_pct > 0 else f"${rule.discount_amount:.2f} de desc."
        return True, f"Promoción aplicada: {rule.name} ({desc})."

    def remove_promo_code(self) -> None:
        """Quita el código promocional activo."""
        self.active_promo = None
        self.pricing_service.calculate_totals(self.cart, None)

    def get_totals(self) -> Tuple[float, float, float]:
        """Devuelve (subtotal, total_descuentos, total_final_base) sin recargo a meses."""
        return self.pricing_service.calculate_totals(self.cart, self.active_promo)

    def get_payment_breakdown(
        self,
        payment_method: PaymentMethod = PaymentMethod.CARD,
        installment_months: Optional[int] = None,
    ) -> dict:
        """Calcula el desglose completo (subtotal, descuentos, recargo +15%, mensualidad)."""
        return self.pricing_service.calculate_payment_breakdown(
            self.cart,
            self.active_promo,
            payment_method=payment_method,
            installment_months=installment_months,
            strict=False,
        )

    def is_installments_eligible(self) -> bool:
        """Indica si el monto actual del carrito supera los $500.00 MXN para pago a meses."""
        _, _, base_total = self.get_totals()
        return self.pricing_service.is_installments_eligible(base_total)

    def generate_receipt_number(self) -> str:
        """Genera un folio único legible para el ticket."""
        date_str = datetime.now().strftime("%Y%m%d")
        rand_suffix = f"{random.randint(1000, 9999)}"
        return f"VEL-{date_str}-{rand_suffix}"

    def checkout(
        self,
        payment_method: PaymentMethod,
        notes: Optional[str] = None,
        installment_months: Optional[int] = None,
    ) -> Sale:
        """Valida existencias y reglas de pago, ejecuta la venta atómica y guarda el ticket."""
        if not self.cart:
            raise ValueError("El carrito está vacío. Agrega artículos antes de cobrar.")

        breakdown = self.pricing_service.calculate_payment_breakdown(
            self.cart,
            self.active_promo,
            payment_method=payment_method,
            installment_months=installment_months,
            strict=True,
        )
        receipt_no = self.generate_receipt_number()
        promo_str = self.active_promo.promo_code if self.active_promo else None

        sale = self.sales_repo.record_sale_atomically(
            receipt_number=receipt_no,
            cart_items=self.cart,
            subtotal=breakdown["subtotal"],
            discount_total=breakdown["discount_total"],
            surcharge_total=breakdown["surcharge_total"],
            final_total=breakdown["final_total"],
            payment_method=payment_method,
            installment_months=breakdown["installment_months"],
            monthly_payment=breakdown["monthly_payment"],
            promo_code=promo_str,
            notes=notes,
        )

        receipt_text = self.format_receipt_text(sale)
        self.save_receipt_file(sale.receipt_number, receipt_text)

        self.clear_cart()
        return sale

    @staticmethod
    def _wrap_text(text: str, width: int, initial_indent: str = "", subsequent_indent: str = "") -> List[str]:
        """Envuelve texto largo sin partir palabras a la mitad."""
        clean = " ".join((text or "").split())
        if not clean:
            return []
        return textwrap.wrap(
            clean,
            width=width,
            initial_indent=initial_indent,
            subsequent_indent=subsequent_indent,
            break_long_words=False,
            break_on_hyphens=False,
        )

    def format_receipt_text(self, sale: Sale) -> str:
        """Genera un ticket de venta limpio en texto monoespaciado sin cortes de palabra."""
        ticket_width = 56
        divider = "=" * ticket_width
        subdivider = "-" * ticket_width
        date_display = (
            sale.created_at.strftime("%Y-%m-%d %H:%M:%S")
            if sale.created_at
            else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )

        payment_label = sale.payment_method.display_name
        if sale.payment_method == PaymentMethod.INSTALLMENTS and sale.installment_months:
            payment_label = f"A meses ({sale.installment_months} mes{'es' if sale.installment_months > 1 else ''})"

        lines = [divider]
        for header_line in (
            config.STORE_NAME,
            config.STORE_SLOGAN,
            config.STORE_ADDRESS,
            f"Tel: {config.STORE_PHONE}",
        ):
            for wrapped in self._wrap_text(header_line, ticket_width):
                lines.append(wrapped.center(ticket_width))

        lines.extend([
            divider,
            f"Folio Ticket: {sale.receipt_number:<18} Fecha: {date_display[:16]}",
            f"Método Pago:  {payment_label:<30}",
            divider,
            f"{'Artículo / Variante':<28} {'Cant.':>6} {'Precio':>9} {'Importe':>9}",
            subdivider,
        ])

        for item in sale.items:
            for name_line in self._wrap_text(item.product_name, ticket_width):
                lines.append(name_line)

            # Mostrar familia olfativa cuando aplique (fragancias / decants)
            if self.product_repo is not None:
                prod = self.product_repo.get_product_by_id(item.product_id)
                if prod and prod.olfactory_family and prod.olfactory_family != "N/A":
                    for fam_line in self._wrap_text(
                        f"Familia olfativa: {prod.olfactory_family}",
                        ticket_width,
                        initial_indent="  ",
                        subsequent_indent="  ",
                    ):
                        lines.append(fam_line)

            qty_str = f"{item.quantity:.1f}ml" if item.category == ProductType.FRAGRANCE_DECANT.value else f"{int(item.quantity)}"
            variant_lines = self._wrap_text(item.variant_info, width=26) or [""]
            lines.append(
                f"  {variant_lines[0]:<26} {qty_str:>6} ${item.unit_price:>8.2f} ${item.line_subtotal:>8.2f}"
            )
            for extra_var in variant_lines[1:]:
                lines.append(f"  {extra_var}")

            if item.line_discount > 0:
                lines.append(f"  * Descuento por Volumen/Pares:         -${item.line_discount:>8.2f}")

        lines.extend([
            subdivider,
            f"{'Subtotal:':<44} ${sale.subtotal:>10.2f}",
        ])

        if sale.discount_total > 0:
            promo_note = f" (incl. {sale.promo_code})" if sale.promo_code else ""
            discount_label = f"Total Descuentos{promo_note}:"
            if len(discount_label) <= 44:
                lines.append(f"{discount_label:<44} -${sale.discount_total:>9.2f}")
            else:
                lines.extend(self._wrap_text(discount_label, ticket_width))
                lines.append(f"{'':<44} -${sale.discount_total:>9.2f}")

        if sale.surcharge_total > 0:
            lines.append(f"{'Recargo Pago a Meses (+15%):':<44} +${sale.surcharge_total:>9.2f}")

        lines.extend([
            divider,
            f"{'TOTAL A PAGAR (MXN):':<44} ${sale.final_total:>10.2f}",
        ])

        if sale.payment_method == PaymentMethod.INSTALLMENTS and sale.installment_months and sale.monthly_payment:
            plan_label = f"Plan ({sale.installment_months}x pagos mensuales):"
            lines.append(f"{plan_label:<44} ${sale.monthly_payment:>10.2f}")

        lines.append(divider)

        if sale.notes:
            lines.extend(
                self._wrap_text(
                    sale.notes,
                    width=ticket_width,
                    initial_indent="Notas: ",
                    subsequent_indent="       ",
                )
            )

        lines.append("")
        for footer_line in (
            "¡Gracias por tu compra en Vellor!",
            "Decants extraídos al momento 100% originales.",
            "Calzado garantizado auténtico (Deadstock).",
        ):
            for wrapped in self._wrap_text(footer_line, ticket_width):
                lines.append(wrapped.center(ticket_width))
        lines.append(divider)

        return "\n".join(lines)

    def save_receipt_file(self, receipt_number: str, content: str) -> Path:
        """Guarda el ticket en texto dentro del directorio receipts/."""
        file_path = config.RECEIPTS_DIR / f"{receipt_number}.txt"
        return self.save_receipt_to_path(content, file_path)

    @staticmethod
    def save_receipt_to_path(content: str, destination_path: Union[str, Path]) -> Path:
        """Exporta el contenido del ticket a una ruta específica elegida por el usuario."""
        target = Path(destination_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(content)
        return target
