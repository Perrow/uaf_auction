"""Public lookup for sales confirmed at the fixed-price checkout."""

import hashlib
import hmac
import time

from flask import current_app, make_response, render_template, request

from database import database_connection
from receipt_codes import CODE_PATTERN, normalize_receipt_code


MAX_ATTEMPTS = 15
WINDOW_SECONDS = 60


def _track_attempt(conn):
    secret = current_app.secret_key
    if isinstance(secret, str):
        secret = secret.encode()
    client = (request.remote_addr or "").encode()
    client_key = hmac.new(secret, client, hashlib.sha256).hexdigest()
    now = int(time.time())
    conn.execute("DELETE FROM receipt_lookup_limits WHERE expires_at <= ?", (now,))
    result = conn.execute(
        """
        INSERT INTO receipt_lookup_limits VALUES (?, ?, 1)
        ON CONFLICT(client_key) DO UPDATE SET attempts = attempts + 1
        WHERE attempts < ?
        """,
        (client_key, now + WINDOW_SECONDS, MAX_ATTEMPTS),
    )
    return result.rowcount == 1


def _format_cents(cents):
    kronor, remainder = divmod(cents, 100)
    return f"{kronor},{remainder:02d} kr"


def find_receipt():
    receipt = None
    items = []
    error = None
    status = 200
    if request.method == "POST":
        code = normalize_receipt_code(request.form.get("receipt_code", ""))
        with database_connection(immediate=True) as conn:
            if not _track_attempt(conn):
                error = "För många försök. Vänta en minut och försök sedan igen."
                status = 429
            elif CODE_PATTERN.fullmatch(code):
                receipt = conn.execute(
                    "SELECT event_name, event_date, sold_at, total_cents FROM digital_receipts WHERE receipt_code = ?",
                    (code,),
                ).fetchone()
                if receipt:
                    items = conn.execute(
                        """
                        SELECT post_number, item_name, price_cents
                        FROM digital_receipt_items WHERE receipt_code = ? ORDER BY post_number
                        """,
                        (code,),
                    ).fetchall()

        if not receipt and not error:
            error = "Inget kvitto hittades. Kontrollera koden i ditt Swish-meddelande."
            status = 404

    response = make_response(
        render_template("find_receipt.html", receipt=receipt, items=items, error=error, money=_format_cents),
        status,
    )
    response.headers["Cache-Control"] = "no-store"
    if status == 429:
        response.headers["Retry-After"] = str(WINDOW_SECONDS)
    return response


def register_routes(app):
    app.add_url_rule("/hamta-kvitto", view_func=find_receipt, methods=["GET", "POST"])
