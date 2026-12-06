"""Administrative correction of an unlinked, previously registered sale."""

from datetime import datetime, timezone
from typing import NamedTuple

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user
from itsdangerous import BadData, URLSafeTimedSerializer

from database import database_connection


class PostSale(NamedTuple):
    post_id: int
    seller_id: int
    name: str
    sold_on: str | None
    sold_price: float | None
    sold_by: str | None
    sold_at: str | None
    payment_id: int | None
    closed: bool
    last_correction_id: int | None
    event_name: str | None
    event_date: str | None
    event_generation: int

    def blocking_reason(self):
        if self.payment_id is not None:
            return (
                "Posten ingår i en registrerad betalning. Eventuella betalningsfel "
                "måste hanteras separat för hela köpet."
            )
        if self.sold_on in (None, "", "unsold"):
            return "Posten är redan osåld."
        if self.closed:
            return "Säljaren är stängd. Kontrollera avräkningen innan försäljningen korrigeras."
        return None


def _get_post_sale(conn, post_id):
    row = conn.execute(
        """
        SELECT posts.obj_id, posts.seller_id,
               COALESCE(NULLIF(posts.plain_name, ''), posts.scientific_name, ''),
               posts.sold_on, posts.sold_price, posts.sold_by, posts.time_stamp_sold,
               posts.payment_id, COALESCE(posts.is_closed = 'yes', 0) OR COALESCE(sellers.is_closed = 'yes', 0),
               (SELECT MAX(correction_id) FROM sale_corrections WHERE post_id = posts.obj_id
                AND (event_generation = (SELECT generation FROM event_generation WHERE id = 1)
                     OR (event_generation = 0 AND (SELECT generation FROM event_generation WHERE id = 1) = 1))),
               (SELECT event_name FROM auction_info LIMIT 1), (SELECT date FROM auction_info LIMIT 1),
               (SELECT generation FROM event_generation WHERE id = 1)
        FROM posts LEFT JOIN sellers USING (seller_id)
        WHERE posts.obj_id = ?
        """,
        (post_id,),
    ).fetchone()
    if row is None:
        abort(404)
    return PostSale(*row)


def _confirmation_serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="mark-post-unsold")


def _confirmation_payload(sale):
    return [current_user.get_id(), *sale]


def _save_correction(conn, sale):
    conn.execute(
        """
        INSERT INTO sale_corrections (
            post_id, seller_id, event_name, event_date, previous_sold_on,
            previous_sold_price, previous_sold_by, previous_sold_at,
            corrected_by, corrected_by_name, corrected_at, event_generation
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            sale.post_id, sale.seller_id, sale.event_name, sale.event_date, sale.sold_on,
            sale.sold_price, sale.sold_by, sale.sold_at, current_user.get_id(),
            current_user.name, datetime.now(timezone.utc).isoformat(timespec="seconds"), sale.event_generation,
        ),
    )
    conn.execute(
        """
        UPDATE posts
        SET sold_on = 'unsold', sold_price = NULL, sold_by = NULL, time_stamp_sold = NULL
        WHERE obj_id = ?
        """,
        (sale.post_id,),
    )


def mark_post_unsold(post_id):
    serializer = _confirmation_serializer()
    if request.method == "POST":
        try:
            confirmation = serializer.loads(request.form.get("confirmation", ""), max_age=15 * 60)
        except BadData:
            flash("Bekräftelsen är ogiltig eller har gått ut.")
            return redirect(url_for("mark_post_unsold", post_id=post_id))

        with database_connection(immediate=True) as conn:
            is_current_admin = conn.execute(
                "SELECT 1 FROM sellers WHERE seller_id = ? AND isAdmin = 'yes'",
                (current_user.get_id(),),
            ).fetchone()
            if not is_current_admin:
                abort(403)

            sale = _get_post_sale(conn, post_id)
            reason = sale.blocking_reason()
            if reason:
                flash(reason)
            elif confirmation != _confirmation_payload(sale):
                flash("Försäljningen har ändrats. Kontrollera postuppgifterna och bekräfta igen.")
            else:
                _save_correction(conn, sale)
                flash(f"Post {post_id} är markerad som osåld.")
                return redirect(url_for("list_posts"))
        return redirect(url_for("mark_post_unsold", post_id=post_id))

    with database_connection() as conn:
        sale = _get_post_sale(conn, post_id)
    reason = sale.blocking_reason()
    return render_template(
        "mark_post_unsold.html",
        sale=sale,
        reason=reason,
        confirmation=serializer.dumps(_confirmation_payload(sale)) if reason is None else None,
    )
