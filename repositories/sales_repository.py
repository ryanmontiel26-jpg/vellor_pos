"""Repositorio de ventas para ejecución atómica, validación de stock y reportes."""

from datetime import datetime
from typing import List, Optional, Union
from pathlib import Path

from config import DATABASE_PATH
from database.connection import get_connection, transaction
from models.product import ProductType
from models.sale import CartItem, PaymentMethod, Sale, SaleItem


class InsufficientStockError(Exception):
    """Se lanza cuando un artículo no cuenta con inventario suficiente para la venta."""
    pass


class SalesRepository:
    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        self.db_path = db_path or DATABASE_PATH

    def record_sale_atomically(
        self,
        receipt_number: str,
        cart_items: List[CartItem],
        subtotal: float,
        discount_total: float,
        final_total: float,
        payment_method: PaymentMethod,
        surcharge_total: float = 0.0,
        installment_months: Optional[int] = None,
        monthly_payment: Optional[float] = None,
        promo_code: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Sale:
        """Ejecuta la venta y la deducción de inventario dentro de una transacción SQLite atómica.

        Si algún artículo carece de existencias suficientes, la transacción se revierte
        por completo y se lanza InsufficientStockError.
        """
        if not cart_items:
            raise ValueError("No se puede registrar una venta con el carrito vacío.")

        conn = get_connection(self.db_path)
        try:
            with transaction(conn) as cursor:
                # 1. Descontar inventario de forma atómica con WHERE stock >= cantidad
                for item in cart_items:
                    prod = item.product
                    qty = item.quantity

                    if prod.category == ProductType.FRAGRANCE_SEALED:
                        cursor.execute(
                            """UPDATE products
                               SET stock_units = stock_units - ?
                               WHERE id = ? AND stock_units >= ?""",
                            (int(qty), prod.id, int(qty)),
                        )
                        if cursor.rowcount == 0:
                            cursor.execute("SELECT stock_units FROM products WHERE id = ?", (prod.id,))
                            row = cursor.fetchone()
                            avail = row["stock_units"] if row else 0
                            raise InsufficientStockError(
                                f"Stock insuficiente para el perfume sellado '{prod.name}'. "
                                f"Solicitado: {int(qty)}, Disponible: {avail}."
                            )

                    elif prod.category == ProductType.FRAGRANCE_DECANT:
                        cursor.execute(
                            """UPDATE products
                               SET stock_ml = stock_ml - ?
                               WHERE id = ? AND stock_ml >= ?""",
                            (round(float(qty), 2), prod.id, round(float(qty), 2)),
                        )
                        if cursor.rowcount == 0:
                            cursor.execute("SELECT stock_ml FROM products WHERE id = ?", (prod.id,))
                            row = cursor.fetchone()
                            avail = row["stock_ml"] if row else 0.0
                            raise InsufficientStockError(
                                f"Mililitros insuficientes para '{prod.name}'. "
                                f"Solicitado: {qty:.1f} ml, Disponible: {avail:.1f} ml."
                            )

                    elif prod.category == ProductType.FOOTWEAR:
                        if not item.selected_size:
                            raise ValueError(f"El calzado '{prod.name}' debe tener una talla seleccionada.")

                        cursor.execute(
                            """UPDATE footwear_sizes
                               SET stock = stock - ?
                               WHERE product_id = ? AND size = ? AND stock >= ?""",
                            (int(qty), prod.id, item.selected_size, int(qty)),
                        )
                        if cursor.rowcount == 0:
                            cursor.execute(
                                "SELECT stock FROM footwear_sizes WHERE product_id = ? AND size = ?",
                                (prod.id, item.selected_size),
                            )
                            row = cursor.fetchone()
                            avail = row["stock"] if row else 0
                            raise InsufficientStockError(
                                f"Stock insuficiente para '{prod.name}' (Talla {item.selected_size}). "
                                f"Solicitado: {int(qty)}, Disponible: {avail}."
                            )

                # 2. Insertar cabecera de venta (hora local legible)
                local_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute(
                    """INSERT INTO sales (
                           receipt_number, subtotal, discount_total, surcharge_total,
                           final_total, payment_method, installment_months, monthly_payment,
                           promo_code, notes, created_at
                       )
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        receipt_number,
                        subtotal,
                        discount_total,
                        surcharge_total,
                        final_total,
                        payment_method.value,
                        installment_months,
                        monthly_payment,
                        promo_code,
                        notes,
                        local_ts,
                    ),
                )
                sale_id = cursor.lastrowid

                # 3. Insertar conceptos de venta
                sale_items: List[SaleItem] = []
                for item in cart_items:
                    cursor.execute(
                        """INSERT INTO sale_items (
                               sale_id, product_id, category, product_name, variant_info,
                               quantity, unit_price, line_subtotal, line_discount, line_total
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            sale_id,
                            item.product.id,
                            item.product.category.value,
                            item.product.name,
                            item.variant_info,
                            item.quantity,
                            item.unit_price,
                            item.line_subtotal,
                            item.line_discount,
                            item.line_total,
                        ),
                    )
                    sale_items.append(
                        SaleItem(
                            id=cursor.lastrowid,
                            sale_id=sale_id,
                            product_id=item.product.id,
                            category=item.product.category.value,
                            product_name=item.product.name,
                            variant_info=item.variant_info,
                            quantity=item.quantity,
                            unit_price=item.unit_price,
                            line_subtotal=item.line_subtotal,
                            line_discount=item.line_discount,
                            line_total=item.line_total,
                        )
                    )

                # 4. Si la venta es a meses / crédito, abrir cuenta a crédito con movimiento inicial
                if payment_method == PaymentMethod.INSTALLMENTS:
                    months = installment_months or 1
                    monthly = monthly_payment if monthly_payment is not None else round(final_total / months, 2)
                    customer_name = (notes or "").strip() or "Cliente General"
                    cursor.execute(
                        """INSERT INTO credit_accounts (
                               sale_id, receipt_number, customer_name, original_total, remaining_balance,
                               installment_months, monthly_payment, status, created_at, updated_at
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?)""",
                        (sale_id, receipt_number, customer_name, final_total, final_total, months, monthly, local_ts, local_ts),
                    )
                    credit_id = cursor.lastrowid
                    cursor.execute(
                        """INSERT INTO credit_movements (
                               credit_account_id, action_type, amount_delta, previous_balance, new_balance, note, created_at
                           ) VALUES (?, 'OPENING', ?, 0.0, ?, ?, ?)""",
                        (credit_id, final_total, final_total, f"Apertura plan {months} mes{'es' if months > 1 else ''} (+15%)", local_ts),
                    )

            return Sale(
                id=sale_id,
                receipt_number=receipt_number,
                subtotal=subtotal,
                discount_total=discount_total,
                surcharge_total=surcharge_total,
                final_total=final_total,
                payment_method=payment_method,
                installment_months=installment_months,
                monthly_payment=monthly_payment,
                promo_code=promo_code,
                notes=notes,
                created_at=datetime.fromisoformat(local_ts),
                items=sale_items,
            )
        finally:
            conn.close()

    def get_sale_by_receipt(self, receipt_number: str) -> Optional[Sale]:
        """Obtiene una venta completa y sus artículos mediante el número de ticket."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM sales WHERE receipt_number = ?", (receipt_number,))
        sale_row = cursor.fetchone()
        if not sale_row:
            conn.close()
            return None

        cursor.execute("SELECT * FROM sale_items WHERE sale_id = ? ORDER BY id ASC", (sale_row["id"],))
        item_rows = cursor.fetchall()
        conn.close()

        items = [
            SaleItem(
                id=r["id"],
                sale_id=r["sale_id"],
                product_id=r["product_id"],
                category=r["category"],
                product_name=r["product_name"],
                variant_info=r["variant_info"],
                quantity=r["quantity"],
                unit_price=r["unit_price"],
                line_subtotal=r["line_subtotal"],
                line_discount=r["line_discount"],
                line_total=r["line_total"],
            )
            for r in item_rows
        ]

        return Sale(
            id=sale_row["id"],
            receipt_number=sale_row["receipt_number"],
            subtotal=sale_row["subtotal"],
            discount_total=sale_row["discount_total"],
            surcharge_total=sale_row["surcharge_total"] if "surcharge_total" in sale_row.keys() else 0.0,
            final_total=sale_row["final_total"],
            payment_method=PaymentMethod(sale_row["payment_method"]),
            installment_months=sale_row["installment_months"] if "installment_months" in sale_row.keys() else None,
            monthly_payment=sale_row["monthly_payment"] if "monthly_payment" in sale_row.keys() else None,
            promo_code=sale_row["promo_code"],
            notes=sale_row["notes"],
            created_at=datetime.fromisoformat(sale_row["created_at"]) if sale_row["created_at"] else None,
            items=items,
        )

    def get_recent_sales(self, limit: int = 50, target_date: Optional[str] = None) -> List[Sale]:
        """Obtiene ventas recientes (opcionalmente filtradas por fecha YYYY-MM-DD)."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()
        if target_date:
            cursor.execute(
                """SELECT id, receipt_number, subtotal, discount_total, surcharge_total, final_total,
                          payment_method, installment_months, monthly_payment, promo_code, notes, created_at
                   FROM sales
                   WHERE DATE(created_at) = DATE(?)
                   ORDER BY id DESC LIMIT ?""",
                (target_date, limit),
            )
        else:
            cursor.execute(
                """SELECT id, receipt_number, subtotal, discount_total, surcharge_total, final_total,
                          payment_method, installment_months, monthly_payment, promo_code, notes, created_at
                   FROM sales
                   ORDER BY id DESC LIMIT ?""",
                (limit,),
            )
        rows = cursor.fetchall()
        conn.close()

        return [
            Sale(
                id=r["id"],
                receipt_number=r["receipt_number"],
                subtotal=r["subtotal"],
                discount_total=r["discount_total"],
                surcharge_total=r["surcharge_total"],
                final_total=r["final_total"],
                payment_method=PaymentMethod(r["payment_method"]),
                installment_months=r["installment_months"],
                monthly_payment=r["monthly_payment"],
                promo_code=r["promo_code"],
                notes=r["notes"],
                created_at=datetime.fromisoformat(r["created_at"]) if r["created_at"] else None,
                items=[],
            )
            for r in rows
        ]

    def get_daily_sales_summary(self, target_date: Optional[str] = None) -> dict:
        """Calcula las métricas agregadas de ventas para una fecha (hoy por defecto)."""
        if not target_date:
            target_date = datetime.now().strftime("%Y-%m-%d")

        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        cursor.execute(
            """SELECT COUNT(*) as tx_count,
                      COALESCE(SUM(subtotal), 0.0) as sum_subtotal,
                      COALESCE(SUM(discount_total), 0.0) as sum_discount,
                      COALESCE(SUM(surcharge_total), 0.0) as sum_surcharge,
                      COALESCE(SUM(final_total), 0.0) as sum_final
               FROM sales
               WHERE DATE(created_at) = DATE(?)""",
            (target_date,),
        )
        totals = cursor.fetchone()

        cursor.execute(
            """SELECT payment_method, COUNT(*) as count, COALESCE(SUM(final_total), 0.0) as total
               FROM sales
               WHERE DATE(created_at) = DATE(?)
               GROUP BY payment_method""",
            (target_date,),
        )
        payment_rows = cursor.fetchall()
        payment_breakdown = {row["payment_method"]: {"count": row["count"], "total": row["total"]} for row in payment_rows}

        cursor.execute(
            """SELECT si.category, COUNT(si.id) as items_sold, COALESCE(SUM(si.line_total), 0.0) as revenue
               FROM sale_items si
               JOIN sales s ON si.sale_id = s.id
               WHERE DATE(s.created_at) = DATE(?)
               GROUP BY si.category""",
            (target_date,),
        )
        category_rows = cursor.fetchall()
        category_breakdown = {
            row["category"]: {"items_sold": row["items_sold"], "revenue": row["revenue"]}
            for row in category_rows
        }

        cursor.execute(
            """SELECT si.product_name, si.variant_info, SUM(si.quantity) as total_qty, SUM(si.line_total) as total_revenue
               FROM sale_items si
               JOIN sales s ON si.sale_id = s.id
               WHERE DATE(s.created_at) = DATE(?)
               GROUP BY si.product_id, si.variant_info
               ORDER BY total_revenue DESC LIMIT 5""",
            (target_date,),
        )
        top_items = [
            {
                "product_name": r["product_name"],
                "variant_info": r["variant_info"],
                "total_qty": r["total_qty"],
                "total_revenue": r["total_revenue"],
            }
            for r in cursor.fetchall()
        ]

        conn.close()

        return {
            "date": target_date,
            "total_transactions": totals["tx_count"],
            "gross_subtotal": round(totals["sum_subtotal"], 2),
            "total_discounts": round(totals["sum_discount"], 2),
            "total_surcharges": round(totals["sum_surcharge"], 2),
            "net_revenue": round(totals["sum_final"], 2),
            "payment_methods": payment_breakdown,
            "categories": category_breakdown,
            "top_selling_items": top_items,
        }

    def get_analytics_data(self, days: Optional[int] = None, target_date: Optional[str] = None) -> dict:
        """Obtiene series históricas y agregados para gráficas de analítica en matplotlib."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        where_clause = "1=1"
        params: list = []
        if target_date:
            where_clause = "DATE(created_at) = DATE(?)"
            params.append(target_date)
        elif days is not None and days > 0:
            where_clause = "DATE(created_at) >= DATE('now', 'localtime', ?)"
            params.append(f"-{days - 1} days")

        # 1. Ingresos por día
        cursor.execute(
            f"""SELECT DATE(created_at) as sale_day,
                       COUNT(*) as tx_count,
                       COALESCE(SUM(final_total), 0.0) as revenue
                FROM sales
                WHERE {where_clause}
                GROUP BY DATE(created_at)
                ORDER BY DATE(created_at) ASC""",
            params,
        )
        revenue_series = [
            {"date": r["sale_day"], "tx_count": r["tx_count"], "revenue": round(r["revenue"], 2)}
            for r in cursor.fetchall()
        ]

        # 2. Productos más vendidos (por ingreso y unidades)
        item_where = where_clause.replace("created_at", "s.created_at")
        cursor.execute(
            f"""SELECT si.product_name,
                       SUM(si.quantity) as total_qty,
                       COALESCE(SUM(si.line_total), 0.0) as total_revenue
                FROM sale_items si
                JOIN sales s ON si.sale_id = s.id
                WHERE {item_where}
                GROUP BY si.product_id, si.product_name
                ORDER BY total_revenue DESC, total_qty DESC
                LIMIT 6""",
            params,
        )
        top_products = [
            {
                "product_name": r["product_name"],
                "total_qty": round(r["total_qty"], 2),
                "total_revenue": round(r["total_revenue"], 2),
            }
            for r in cursor.fetchall()
        ]

        # 3. Distribución por método de pago
        cursor.execute(
            f"""SELECT payment_method,
                       COUNT(*) as tx_count,
                       COALESCE(SUM(final_total), 0.0) as total
                FROM sales
                WHERE {where_clause}
                GROUP BY payment_method
                ORDER BY total DESC""",
            params,
        )
        payment_breakdown = [
            {"method": r["payment_method"], "count": r["tx_count"], "total": round(r["total"], 2)}
            for r in cursor.fetchall()
        ]

        conn.close()
        return {
            "revenue_over_time": revenue_series,
            "top_products": top_products,
            "payment_distribution": payment_breakdown,
        }
