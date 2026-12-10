"""Modelos de dominio para cuentas a crédito / meses y su historial de movimientos."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional


class CreditStatus(str, Enum):
    ACTIVE = "ACTIVE"
    SETTLED = "SETTLED"

    @property
    def display_name(self) -> str:
        if self == CreditStatus.ACTIVE:
            return "Activo"
        if self == CreditStatus.SETTLED:
            return "Liquidado"
        return self.value


class CreditActionType(str, Enum):
    OPENING = "OPENING"
    PAYMENT = "PAYMENT"
    SURCHARGE = "SURCHARGE"
    DISCOUNT = "DISCOUNT"
    ADJUSTMENT = "ADJUSTMENT"
    STATUS_CHANGE = "STATUS_CHANGE"

    @property
    def display_name(self) -> str:
        labels = {
            CreditActionType.OPENING: "Apertura de Plan",
            CreditActionType.PAYMENT: "Abono / Pago",
            CreditActionType.SURCHARGE: "Cargo / Recargo",
            CreditActionType.DISCOUNT: "Descuento / Bonificación",
            CreditActionType.ADJUSTMENT: "Ajuste Manual",
            CreditActionType.STATUS_CHANGE: "Cambio de Estado",
        }
        return labels.get(self, self.value)


@dataclass
class CreditMovement:
    id: Optional[int]
    credit_account_id: int
    action_type: CreditActionType
    amount_delta: float
    previous_balance: float
    new_balance: float
    note: Optional[str] = None
    created_at: Optional[datetime] = None


@dataclass
class CreditAccount:
    id: Optional[int]
    sale_id: int
    receipt_number: str
    customer_name: str
    original_total: float
    remaining_balance: float
    installment_months: int
    monthly_payment: float
    status: CreditStatus = CreditStatus.ACTIVE
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    history: List[CreditMovement] = field(default_factory=list)

    @property
    def paid_amount(self) -> float:
        return max(0.0, round(self.original_total - self.remaining_balance, 2))
