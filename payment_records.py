# coding=utf-8

"""Payment records for flea-market sales."""

from database import database_connection
from sales_permissions import sales_required

import datetime
import hashlib
import secrets
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required


SESSION_KEY = 'pending_flea_market_payment'


def _timestamp(now=None):
    value = now or datetime.datetime.now()
    return value.strftime('%Y-%m-%d %H:%M:%S')


def normalize_items(items):
    """Normalize (post_id, price) pairs for stable comparison and hashing."""
    normalized = []
    seen = set()

    for post_id, price_value in items:
        post_id = str(post_id).strip()
        if not post_id.isdigit():
            raise ValueError('Ogiltigt postnummer.')
        post_id = str(int(post_id))
        if post_id in seen:
            raise ValueError('Samma postnummer kan inte registreras flera gånger.')
        seen.add(post_id)

        try:
            price = Decimal(str(price_value).strip()).quantize(Decimal('0.01'))
        except (InvalidOperation, ValueError):
            raise ValueError('Alla poster måste ha ett giltigt pris.')
        if not price.is_finite() or price <= 0:
            raise ValueError('Alla poster måste ha ett pris större än noll.')

        normalized.append((post_id, price))

    if not normalized:
        raise ValueError('Inga poster angavs för betalningen.')

    return normalized


def items_signature(items):
    normalized = normalize_items(items)
    canonical = '|'.join(
        '{}:{}'.format(post_id, format(price, '.2f'))
        for post_id, price in normalized
    )
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _checkout_token():
    if SESSION_KEY not in session or not isinstance(session[SESSION_KEY], str):
        session[SESSION_KEY] = secrets.token_urlsafe(24)
    return session[SESSION_KEY]


def _pending_receipt(conn):
    return conn.execute(
        """
        SELECT p.payment_id, p.reference, r.receipt_code, r.items_signature, r.qr_ready, p.amount
        FROM pending_receipts r JOIN payments p ON p.payment_id = r.payment_id
        WHERE r.checkout_token = ? AND r.cashier_id = ? AND p.confirmed_at IS NULL
        """,
        (_checkout_token(), current_user.get_id()),
    ).fetchone()


def _receipt_code(conn):
    while True:
        code = secrets.token_urlsafe(16)
        exists = conn.execute(
            """
            SELECT 1 FROM digital_receipts WHERE receipt_code = ?
            UNION ALL
            SELECT 1 FROM pending_receipts WHERE receipt_code = ?
            """,
            (code, code),
        ).fetchone()
        if not exists:
            return code


def create_pending_payment(items):
    """Reuse the active basket or allocate a new payment and receipt code."""
    items = normalize_items(items)
    amount = sum(price for _, price in items)
    signature = items_signature(items)
    now = datetime.datetime.now()
    year = now.strftime('%Y')
    with database_connection(timeout=30, immediate=True) as conn:
        pending = _pending_receipt(conn)
        if pending and pending[3] == signature:
            return pending[:3]
        conn.execute("DELETE FROM pending_receipts WHERE checkout_token = ?", (_checkout_token(),))
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT MAX(CAST(SUBSTR(reference, 5, 4) AS INTEGER))
            FROM payments
            WHERE LENGTH(reference) = 8
              AND SUBSTR(reference, 1, 4) = ?
            ''',
            [year],
        )
        row = cur.fetchone()
        sequence = (row[0] or 0) + 1
        if sequence > 9999:
            raise ValueError('Det finns inga fler betalningsreferenser kvar för {}.'.format(year))

        reference = '{}{:04d}'.format(year, sequence)
        cur.execute(
            '''
            INSERT INTO payments (reference, amount, created_at, confirmed_at)
            VALUES (?, ?, ?, NULL)
            ''',
            [reference, format(amount, 'f'), _timestamp(now)],
        )
        payment_id = cur.lastrowid
        code = _receipt_code(conn)
        conn.execute(
            "INSERT INTO pending_receipts (checkout_token, cashier_id, payment_id, items_signature, receipt_code) VALUES (?, ?, ?, ?, ?)",
            (_checkout_token(), current_user.get_id(), payment_id, signature, code),
        )
        return payment_id, reference, code


def mark_payment_qr_ready(payment_id):
    with database_connection(immediate=True) as conn:
        return conn.execute(
            "UPDATE pending_receipts SET qr_ready = 1 WHERE checkout_token = ? AND cashier_id = ? AND payment_id = ?",
            (_checkout_token(), current_user.get_id(), payment_id),
        ).rowcount == 1


def _parse_sale_items():
    pairs = zip(
        request.form.getlist('post_id'),
        request.form.getlist('price'),
    )
    return normalize_items(
        (post_id, price)
        for post_id, price in pairs
        if str(post_id).strip()
    )


def _confirm_flea_market_payment():
    items = _parse_sale_items()
    total = sum(price for _, price in items)
    sold_at = _timestamp()
    sold_by = current_user.get_id()

    with database_connection(timeout=30, immediate=True) as conn:
        pending = _pending_receipt(conn)
        if pending is None or not pending[4]:
            raise ValueError('Skapa en Swish-QR innan betalningen bekräftas.')
        payment_id, reference, code, expected_signature, _, stored_amount = pending
        submitted_payment_id = request.form.get('checkout_payment_id', str(payment_id))
        if submitted_payment_id != str(payment_id) or items_signature(items) != expected_signature:
            raise ValueError('Posterna eller priserna har ändrats sedan QR-koden skapades. Skapa en ny QR-kod.')
        if Decimal(str(stored_amount)).quantize(Decimal('0.01')) != total:
            raise ValueError('Betalningsbeloppet stämmer inte med posternas summa. Skapa en ny QR-kod.')

        cur = conn.cursor()
        receipt_items = []
        for post_id, price in items:
            cur.execute(
                'SELECT sold_on, payment_id, plain_name, scientific_name FROM posts WHERE obj_id = ?',
                [post_id],
            )
            post = cur.fetchone()
            if post is None:
                raise ValueError('Post {} finns inte i databasen.'.format(post_id))
            if post[0] not in (None, '', 'unsold') or post[1] is not None:
                raise ValueError('Post {} är redan såld.'.format(post_id))

            cur.execute(
                '''
                UPDATE posts
                SET sold_price = ?,
                    sold_on = ?,
                    time_stamp_sold = ?,
                    sold_by = ?,
                    payment_id = ?
                WHERE obj_id = ?
                ''',
                [format(price, 'f'), 'fasta bordet', sold_at, sold_by, payment_id, post_id],
            )
            name = next((name.strip() for name in post[2:] if name and name.strip()), f'Post {post_id}')
            receipt_items.append((code, post_id, name, int(price * 100)))

        event_name, event_date = conn.execute(
            "SELECT event_name, date FROM auction_info"
        ).fetchone()
        conn.execute(
            "INSERT INTO digital_receipts VALUES (?, ?, ?, ?, ?, ?)",
            (code, event_name or "Auktion", event_date, sold_at, reference, int(total * 100)),
        )
        conn.executemany("INSERT INTO digital_receipt_items VALUES (?, ?, ?, ?)", receipt_items)
        cur.execute(
            'UPDATE payments SET confirmed_at = ? WHERE payment_id = ?',
            [sold_at, payment_id],
        )
        conn.execute("DELETE FROM pending_receipts WHERE checkout_token = ?", (_checkout_token(),))
        return reference, len(items)


@sales_required
def cancel_flea_market_payment():
    payload = request.get_json(silent=True)
    payment_id = payload.get("payment_id", "") if isinstance(payload, dict) else ""
    if not isinstance(payment_id, str) or not payment_id.isascii() or not payment_id.isdecimal():
        abort(400)
    with database_connection(immediate=True) as conn:
        conn.execute(
            "DELETE FROM pending_receipts WHERE checkout_token = ? AND cashier_id = ? AND payment_id = ?",
            (_checkout_token(), current_user.get_id(), payment_id),
        )
    return "", 204


@login_required
def payment_report():
    if not current_user.is_admin:
        flash('Du måste vara administratör för att komma åt sidan.')
        return redirect(url_for('index'))

    with database_connection(timeout=30) as conn:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT reference, amount, confirmed_at
            FROM payments
            ORDER BY payment_id DESC
            '''
        )
        payments = cur.fetchall()

    return render_template('payment_report.html', payments=payments)


def _wrap_flea_market(original_view):
    @wraps(original_view)
    @sales_required
    def wrapped(*args, **kwargs):
        if request.method != 'POST':
            _checkout_token()
            return original_view(*args, **kwargs)

        try:
            reference, item_count = _confirm_flea_market_payment()
        except ValueError as exc:
            flash(str(exc))
            return redirect(url_for('flea_market'))

        flash(
            'Betalning {} bekräftad. {} poster registrerades som sålda.'.format(
                reference,
                item_count,
            )
        )
        return redirect(url_for('flea_market'))

    return wrapped


def register_routes(app):
    """Attach payment handling to existing routes."""

    app.add_url_rule('/loppis/avbryt', view_func=cancel_flea_market_payment, methods=['POST'])

    if 'payment_report' not in app.view_functions:
        app.add_url_rule(
            '/reports/payments',
            endpoint='payment_report',
            view_func=payment_report,
            methods=['GET'],
        )

    if app.config.get('_PAYMENT_RECORDS_VIEWS_WRAPPED'):
        return

    if 'flea_market' in app.view_functions:
        app.view_functions['flea_market'] = _wrap_flea_market(
            app.view_functions['flea_market']
        )
    app.config['_PAYMENT_RECORDS_VIEWS_WRAPPED'] = True
