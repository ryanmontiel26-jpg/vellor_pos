"""Servicio de administración de cuentas a crédito / meses e historial de movimientos."""

from typing import List, Optional
from models.credit import CreditAccount, CreditActionType, CreditStatus
from repositories.credit_repository import CreditRepository


class CreditService:
    def __init__(self, credit_repo: CreditRepository):
        self.credit_repo = credit_repo

    def list_accounts(self, status_filter: Optional[CreditStatus] = None) -> List[CreditAccount]:
        """Devuelve todas las cuentas a crédito con su historial."""
        return self.credit_repo.get_accounts(status_filter=status_filter, include_history=True)

    def get_account(self, account_id: int) -> Optional[CreditAccount]:
        """Obtiene una cuenta por ID con su historial completo."""
        return self.credit_repo.get_account_by_id(account_id)

    def register_payment(self, account_id: int, amount: float, note: Optional[str] = None) -> CreditAccount:
        """Registra un abono parcial o liquidación total validando montos positivos y no negativos."""
        if amount <= 0:
            raise ValueError("El monto del abono debe ser mayor a cero.")

        account = self.credit_repo.get_account_by_id(account_id)
        if not account:
            raise ValueError("Cuenta de crédito no encontrada.")
        if account.remaining_balance <= 0:
            raise ValueError("Esta cuenta ya está liquidada en $0.00 MXN.")
        if round(amount, 2) > round(account.remaining_balance, 2):
            raise ValueError(
                f"El abono (${amount:.2f} MXN) excede el saldo pendiente (${account.remaining_balance:.2f} MXN)."
            )

        clean_note = (note or "").strip() or (
            "Liquidación total de cuenta" if round(amount, 2) == round(account.remaining_balance, 2) else "Abono a cuenta"
        )
        return self.credit_repo.apply_balance_movement(
            account_id=account_id,
            action_type=CreditActionType.PAYMENT,
            amount_delta=-round(amount, 2),
            note=clean_note,
        )

    def apply_adjustment(
        self,
        account_id: int,
        action_type: CreditActionType,
        amount: float,
        note: Optional[str] = None,
    ) -> CreditAccount:
        """Aplica un cargo (+), descuento (-) o ajuste manual sobre el saldo restante."""
        if action_type == CreditActionType.DISCOUNT:
            if amount <= 0:
                raise ValueError("El descuento debe ser mayor a cero.")
            delta = -round(amount, 2)
            default_note = "Bonificación / descuento aplicado"
        elif action_type == CreditActionType.SURCHARGE:
            if amount <= 0:
                raise ValueError("El cargo debe ser mayor a cero.")
            delta = round(amount, 2)
            default_note = "Cargo adicional aplicado"
        elif action_type == CreditActionType.ADJUSTMENT:
            if round(amount, 2) == 0.0:
                raise ValueError("El ajuste no puede ser $0.00.")
            delta = round(amount, 2)
            default_note = "Ajuste manual de saldo"
        else:
            raise ValueError("Tipo de ajuste no soportado.")

        return self.credit_repo.apply_balance_movement(
            account_id=account_id,
            action_type=action_type,
            amount_delta=delta,
            note=(note or "").strip() or default_note,
        )

    def change_status(self, account_id: int, new_status: CreditStatus, note: Optional[str] = None) -> CreditAccount:
        """Actualiza el estado de la cuenta (Activo / Liquidado) con validación."""
        return self.credit_repo.update_account_status(account_id, new_status, note)

    def get_portfolio_summary(self) -> dict:
        """Devuelve totales agregados de la cartera de créditos."""
        accounts = self.credit_repo.get_accounts(include_history=False)
        active = [a for a in accounts if a.status == CreditStatus.ACTIVE]
        settled = [a for a in accounts if a.status == CreditStatus.SETTLED]
        total_remaining = round(sum(a.remaining_balance for a in active), 2)
        total_collected = round(sum(a.paid_amount for a in accounts), 2)
        return {
            "active_count": len(active),
            "settled_count": len(settled),
            "total_remaining": total_remaining,
            "total_collected": total_collected,
        }
