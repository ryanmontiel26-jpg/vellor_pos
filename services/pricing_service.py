"""Lógica de negocio para precios, descuentos por volumen, promociones y pago a meses."""

from typing import List, Optional, Tuple
import config
from models.product import ProductType
from models.discount import DiscountRule, DiscountType
from models.sale import CartItem, PaymentMethod


class PricingService:
    def __init__(self, discount_rules: Optional[List[DiscountRule]] = None):
        self.discount_rules = discount_rules or []

    def update_rules(self, rules: List[DiscountRule]) -> None:
        """Actualiza las reglas de descuento activas."""
        self.discount_rules = rules

    def calculate_cart_item_discount(self, item: CartItem) -> float:
        """Determina el mejor descuento aplicable por línea según volumen o cantidad."""
        applicable_rules = [
            r for r in self.discount_rules
            if r.is_active
            and (r.category_target is None or r.category_target == item.product.category.value)
            and (
                (r.rule_type == DiscountType.VOLUME_ML and item.product.category == ProductType.FRAGRANCE_DECANT)
                or (r.rule_type == DiscountType.BULK_UNITS and item.product.category != ProductType.FRAGRANCE_DECANT)
            )
        ]

        if not applicable_rules:
            return 0.0

        best_discount = 0.0
        for rule in applicable_rules:
            discount = rule.calculate_line_discount(item.quantity, item.unit_price)
            if discount > best_discount:
                best_discount = discount

        return round(best_discount, 2)

    def calculate_totals(
        self,
        cart_items: List[CartItem],
        promo_rule: Optional[DiscountRule] = None,
    ) -> Tuple[float, float, float]:
        """Calcula (subtotal, total_descuentos, total_final) para el carrito.

        Primero aplica descuentos por volumen en artículos elegibles y luego aplica
        el código promocional sobre el saldo restante.
        """
        subtotal = 0.0
        line_discount_sum = 0.0

        for item in cart_items:
            item.line_discount = self.calculate_cart_item_discount(item)
            subtotal += item.line_subtotal
            line_discount_sum += item.line_discount

        balance_after_line_discounts = max(0.0, subtotal - line_discount_sum)
        promo_discount = 0.0

        if promo_rule and promo_rule.is_active and promo_rule.rule_type == DiscountType.ORDER_PROMO:
            if promo_rule.discount_pct > 0:
                promo_discount = round(balance_after_line_discounts * (promo_rule.discount_pct / 100.0), 2)
            elif promo_rule.discount_amount > 0:
                promo_discount = min(promo_rule.discount_amount, balance_after_line_discounts)

        total_discounts = round(line_discount_sum + promo_discount, 2)
        final_total = max(0.0, round(subtotal - total_discounts, 2))

        return round(subtotal, 2), total_discounts, final_total

    @staticmethod
    def is_installments_eligible(base_total: float) -> bool:
        """El pago a meses solo se habilita en compras estrictamente mayores a $500 MXN."""
        return round(base_total, 2) > config.INSTALLMENT_MIN_AMOUNT_MXN

    @staticmethod
    def validate_installments(base_total: float, installment_months: Optional[int]) -> int:
        """Valida la regla de compra mínima (> $500 MXN) y el plazo máximo de 3 meses."""
        if not PricingService.is_installments_eligible(base_total):
            raise ValueError(
                f"El pago a meses solo está disponible para compras mayores a "
                f"${config.INSTALLMENT_MIN_AMOUNT_MXN:.2f} MXN (total actual: ${base_total:.2f} MXN)."
            )
        if not isinstance(installment_months, int) or isinstance(installment_months, bool) or not (1 <= installment_months <= config.INSTALLMENT_MAX_MONTHS):
            raise ValueError(
                f"Plazo inválido. El pago a meses permite únicamente 1, 2 o {config.INSTALLMENT_MAX_MONTHS} meses."
            )
        return installment_months

    def calculate_payment_breakdown(
        self,
        cart_items: List[CartItem],
        promo_rule: Optional[DiscountRule] = None,
        payment_method: PaymentMethod = PaymentMethod.CARD,
        installment_months: Optional[int] = None,
        strict: bool = True,
    ) -> dict:
        """Calcula el desglose completo incluyendo recargo del 15% y mensualidad si aplica."""
        subtotal, discount_total, base_total = self.calculate_totals(cart_items, promo_rule)
        eligible = self.is_installments_eligible(base_total)

        surcharge_total = 0.0
        final_total = base_total
        months_applied: Optional[int] = None
        monthly_payment: Optional[float] = None

        if payment_method == PaymentMethod.INSTALLMENTS:
            if strict:
                months_applied = self.validate_installments(base_total, installment_months)
            elif eligible:
                months_applied = installment_months if (isinstance(installment_months, int) and 1 <= installment_months <= config.INSTALLMENT_MAX_MONTHS) else 1

            if months_applied is not None:
                surcharge_total = round(base_total * config.INSTALLMENT_SURCHARGE_RATE, 2)
                final_total = round(base_total + surcharge_total, 2)
                monthly_payment = round(final_total / months_applied, 2)

        return {
            "subtotal": subtotal,
            "discount_total": discount_total,
            "base_total": base_total,
            "surcharge_total": surcharge_total,
            "final_total": final_total,
            "installments_eligible": eligible,
            "installment_months": months_applied,
            "monthly_payment": monthly_payment,
        }
