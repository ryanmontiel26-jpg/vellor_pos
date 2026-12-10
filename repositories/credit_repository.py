"""Repositorio de cuentas a crédito / meses y su historial de movimientos."""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from config import DATABASE_PATH
from database.connection import get_connection, transaction
from models.credit import CreditAccount, CreditActionType, CreditMovement, CreditStatus


class CreditRepository:
    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        self.db_path = db_path or DATABASE_PATH

    def get_accounts(
        self,
        status_filter: Optional[CreditStatus] = None,
        include_history: bool = True,
    ) -> List[CreditAccount]:
        """Lista las cuentas a crédito, opcionalmente filtradas por estado."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        query = "SELECT * FROM credit_accounts WHERE 1=1"
        params: list = []
        if status_filter is not None:
            query += " AND status = ?"
            params.append(status_filter.value)
        query += " ORDER BY CASE status WHEN 'ACTIVE' THEN 0 ELSE 1 END, id DESC"

        cursor.execute(query, params)
        rows = cursor.fetchall()
        accounts = [self._map_account(r) for r in rows]

        if include_history:
            for acc in accounts:
                if acc.id is not None:
                    acc.history = self._get_movements_for_account(cursor, acc.id)

        conn.close()
        return accounts

    def get_account_by_id(self, account_id: int) -> Optional[CreditAccount]:
        """Obtiene una cuenta a crédito junto con su historial de movimientos."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM credit_accounts WHERE id = ?", (account_id,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return None

        account = self._map_account(row)
        account.history = self._get_movements_for_account(cursor, account_id)
        conn.close()
        return account

    def get_account_by_receipt(self, receipt_number: str) -> Optional[CreditAccount]:
        """Busca una cuenta a crédito por su folio de ticket."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM credit_accounts WHERE receipt_number = ?", (receipt_number.strip(),))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return None
        account = self._map_account(row)
        if account.id is not None:
            account.history = self._get_movements_for_account(cursor, account.id)
        conn.close()
        return account

    def apply_balance_movement(
        self,
        account_id: int,
        action_type: CreditActionType,
        amount_delta: float,
        note: Optional[str] = None,
    ) -> CreditAccount:
        """Aplica un cambio atómico de saldo (abono, cargo, descuento o ajuste) y registra auditoría."""
        conn = get_connection(self.db_path)
        try:
            with transaction(conn) as cursor:
                cursor.execute("SELECT * FROM credit_accounts WHERE id = ?", (account_id,))
                row = cursor.fetchone()
                if not row:
                    raise ValueError(f"No se encontró la cuenta de crédito ID {account_id}.")

                prev_balance = round(float(row["remaining_balance"]), 2)
                delta = round(float(amount_delta), 2)
                new_balance = round(prev_balance + delta, 2)

                if new_balance < 0.0:
                    raise ValueError(
                        f"El movimiento dejaría un saldo negativo (${new_balance:.2f} MXN). "
                        f"Saldo disponible: ${prev_balance:.2f} MXN."
                    )

                new_status = CreditStatus.SETTLED if new_balance == 0.0 else CreditStatus.ACTIVE
                local_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                cursor.execute(
                    """UPDATE credit_accounts
                       SET remaining_balance = ?, status = ?, updated_at = ?
                       WHERE id = ?""",
                    (new_balance, new_status.value, local_ts, account_id),
                )
                cursor.execute(
                    """INSERT INTO credit_movements (
                           credit_account_id, action_type, amount_delta,
                           previous_balance, new_balance, note, created_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (account_id, action_type.value, delta, prev_balance, new_balance, note, local_ts),
                )

            updated = self.get_account_by_id(account_id)
            assert updated is not None
            return updated
        finally:
            conn.close()

    def update_account_status(
        self,
        account_id: int,
        new_status: CreditStatus,
        note: Optional[str] = None,
    ) -> CreditAccount:
        """Actualiza el estado de la cuenta validando consistencia con su saldo."""
        conn = get_connection(self.db_path)
        try:
            with transaction(conn) as cursor:
                cursor.execute("SELECT * FROM credit_accounts WHERE id = ?", (account_id,))
                row = cursor.fetchone()
                if not row:
                    raise ValueError(f"No se encontró la cuenta de crédito ID {account_id}.")

                balance = round(float(row["remaining_balance"]), 2)
                if new_status == CreditStatus.SETTLED and balance > 0.0:
                    raise ValueError(
                        f"No se puede marcar como Liquidado con saldo pendiente (${balance:.2f} MXN). "
                        f"Registra primero el pago o descuento total."
                    )
                if new_status == CreditStatus.ACTIVE and balance == 0.0:
                    raise ValueError("No se puede reactivar una cuenta con saldo en $0.00 MXN.")

                local_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute(
                    "UPDATE credit_accounts SET status = ?, updated_at = ? WHERE id = ?",
                    (new_status.value, local_ts, account_id),
                )
                cursor.execute(
                    """INSERT INTO credit_movements (
                           credit_account_id, action_type, amount_delta,
                           previous_balance, new_balance, note, created_at
                       ) VALUES (?, 'STATUS_CHANGE', 0.0, ?, ?, ?, ?)""",
                    (account_id, balance, balance, note or f"Estado actualizado a {new_status.display_name}", local_ts),
                )

            updated = self.get_account_by_id(account_id)
            assert updated is not None
            return updated
        finally:
            conn.close()

    def _get_movements_for_account(self, cursor: sqlite3.Cursor, account_id: int) -> List[CreditMovement]:
        cursor.execute(
            """SELECT * FROM credit_movements
               WHERE credit_account_id = ?
               ORDER BY id DESC""",
            (account_id,),
        )
        rows = cursor.fetchall()
        return [
            CreditMovement(
                id=r["id"],
                credit_account_id=r["credit_account_id"],
                action_type=CreditActionType(r["action_type"]),
                amount_delta=float(r["amount_delta"]),
                previous_balance=float(r["previous_balance"]),
                new_balance=float(r["new_balance"]),
                note=r["note"],
                created_at=datetime.fromisoformat(r["created_at"]) if r["created_at"] else None,
            )
            for r in rows
        ]

    @staticmethod
    def _map_account(row: sqlite3.Row) -> CreditAccount:
        return CreditAccount(
            id=row["id"],
            sale_id=row["sale_id"],
            receipt_number=row["receipt_number"],
            customer_name=row["customer_name"],
            original_total=float(row["original_total"]),
            remaining_balance=float(row["remaining_balance"]),
            installment_months=int(row["installment_months"]),
            monthly_payment=float(row["monthly_payment"]),
            status=CreditStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else None,
            updated_at=datetime.fromisoformat(row["updated_at"]) if row["updated_at"] else None,
        )
