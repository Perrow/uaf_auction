"""Financial calculations shared by the auction reports."""

from typing import NamedTuple


class SellerSettlement(NamedTuple):
    commission: int
    extra_label_fee: float
    payout: int


def calculate_commission(sales_total, commission_rate):
    return int(sales_total * commission_rate + 0.5)


def calculate_seller_settlement(sales_total, commission_rate, extra_label_fees):
    commission = calculate_commission(sales_total, commission_rate)
    available = max(0, sales_total - commission)
    charged_fee = float(min(extra_label_fees, available))
    return SellerSettlement(commission, charged_fee, int(available - charged_fee))


def get_seller_extra_label_fees(conn, seller_id):
    row = conn.execute(
        """
        SELECT COALESCE(SUM(extra_labels.fee), 0)
        FROM extra_labels
        INNER JOIN posts ON posts.obj_id = extra_labels.post_id
        WHERE posts.seller_id = ?
        """,
        (seller_id,),
    ).fetchone()
    return float(row[0] or 0)
