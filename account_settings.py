"""Profile settings and confirmation of an authenticated email-change request."""

import hashlib
import hmac
import secrets
import time
from email.errors import HeaderParseError
from email.headerregistry import Address

import bcrypt
from flask import abort, current_app, flash, make_response, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from database import database_connection
from email_confirmation import TOKEN_LIFETIME_SECONDS, confirmation_token_hash, send_confirmation_email


PROFILE_FIELDS = ("name", "address", "phone", "aquarium_club")


def _account(seller_id):
    with database_connection() as conn:
        return conn.execute(
            """
            SELECT name, address, phone, aquarium_club, email, password
            FROM sellers WHERE seller_id = ?
            """,
            (seller_id,),
        ).fetchone()


def _csrf_token(seller_id):
    current = session.get("account_form")
    if not current or current[0] != seller_id:
        current = [seller_id, secrets.token_urlsafe(24)]
        session["account_form"] = current
    return current[1]


def _validate_email(email):
    if not email.isascii() or not 1 <= len(email) <= 254 or any(char.isspace() for char in email):
        return False
    try:
        address = Address(addr_spec=email)
    except (ValueError, HeaderParseError):
        return False
    return bool(address.domain) and address.addr_spec == email


def _address_taken(conn, email, seller_id):
    return conn.execute(
        "SELECT 1 FROM sellers WHERE lower(email) = ? AND seller_id <> ?",
        (email, seller_id),
    ).fetchone() is not None


def _password_fingerprint(password_hash):
    return hashlib.sha256(password_hash).hexdigest()


def _save_profile(seller_id, values, active_email, new_email, password_hash):
    token = secrets.token_urlsafe(32) if new_email != active_email else None
    with database_connection(immediate=True) as conn:
        if token and _address_taken(conn, new_email, seller_id):
            raise ValueError("E-postadressen används redan.")
        result = conn.execute(
            """
            UPDATE sellers SET name = ?, address = ?, phone = ?, aquarium_club = ?
            WHERE seller_id = ? AND email IS ? AND password IS ?
            """,
            (*values, seller_id, active_email, password_hash),
        )
        if result.rowcount != 1:
            raise ValueError("Kontot har ändrats. Ladda om sidan och försök igen.")
        if token:
            conn.execute(
                """
                INSERT INTO pending_account_email_changes
                    (seller_id, previous_email, new_email, password_fingerprint, token_hash, expires_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(seller_id) DO UPDATE SET
                    previous_email = excluded.previous_email,
                    new_email = excluded.new_email,
                    password_fingerprint = excluded.password_fingerprint,
                    token_hash = excluded.token_hash,
                    expires_at = excluded.expires_at
                """,
                (seller_id, active_email, new_email, _password_fingerprint(password_hash),
                 confirmation_token_hash(token), int(time.time()) + TOKEN_LIFETIME_SECONDS),
            )
    return token


@login_required
def account_settings():
    seller_id = current_user.get_id()
    row = _account(seller_id)
    if row is None:
        abort(404)
    active_email, password_hash = row[-2:]

    if request.method == "POST":
        submitted = request.form.get("csrf_token", "")
        if not hmac.compare_digest(submitted.encode(), _csrf_token(seller_id).encode()):
            abort(400)
        values = tuple(request.form.get(field, "").strip() for field in PROFILE_FIELDS)
        new_email = request.form.get("email", "").strip().lower()
        error = None
        if not values[0] or any(len(value) > 250 for value in values):
            error = "Ange ett namn och högst 250 tecken i varje uppgiftsfält."
        elif new_email != (active_email or "").strip().lower():
            password = request.form.get("current_password", "").strip().encode()
            if not _validate_email(new_email):
                error = "Ange en giltig e-postadress."
            elif not password or len(password) > 72 or not password_hash or not bcrypt.checkpw(password, password_hash):
                error = "Ange ditt nuvarande lösenord för att ändra e-postadressen."
        else:
            new_email = active_email

        if not error:
            try:
                token = _save_profile(seller_id, values, active_email, new_email, password_hash)
            except ValueError as exc:
                error = str(exc)
            else:
                if token:
                    try:
                        send_confirmation_email(
                            new_email, url_for("confirm_account_email", token=token, _external=True),
                        )
                    except Exception:
                        current_app.logger.exception("Kunde inte skicka bekräftelse för ändrad e-postadress")
                        with database_connection() as conn:
                            conn.execute(
                                "DELETE FROM pending_account_email_changes WHERE token_hash = ?",
                                (confirmation_token_hash(token),),
                            )
                        flash("Kontouppgifterna sparades. Bekräftelselänken kunde inte skickas. Försök igen.")
                    else:
                        flash("Kontouppgifterna sparades. Bekräfta den nya adressen via länken som skickats dit.")
                else:
                    flash("Kontouppgifterna sparades.")
                return redirect(url_for("account_settings"))

        return render_template("account_settings.html", profile=(*values, new_email),
                               csrf_token=_csrf_token(seller_id), error=error), 400

    with database_connection() as conn:
        pending = conn.execute(
            "SELECT new_email FROM pending_account_email_changes WHERE seller_id = ? AND expires_at > ?",
            (seller_id, int(time.time())),
        ).fetchone()
    return render_template("account_settings.html", profile=row[:-1], csrf_token=_csrf_token(seller_id),
                           pending_email=pending[0] if pending else None)


def _confirm_email_change(token):
    token_hash = confirmation_token_hash(token)
    now = int(time.time())
    with database_connection(immediate=True) as conn:
        pending = conn.execute(
            """
            SELECT c.seller_id, c.previous_email, c.new_email, c.password_fingerprint, s.email, s.password
            FROM pending_account_email_changes c JOIN sellers s ON s.seller_id = c.seller_id
            WHERE c.token_hash = ? AND c.expires_at > ?
            """,
            (token_hash, now),
        ).fetchone()
        if pending is None:
            return False

        seller_id, previous_email, new_email, fingerprint, active_email, password_hash = pending
        if (previous_email != active_email or not password_hash
                or fingerprint != _password_fingerprint(password_hash)
                or _address_taken(conn, new_email, seller_id)):
            return False

        conn.execute("UPDATE sellers SET email = ? WHERE seller_id = ?", (new_email, seller_id))
        conn.execute(
            """
            INSERT INTO seller_email_confirmation (seller_id, email, confirmed_at) VALUES (?, ?, ?)
            ON CONFLICT(seller_id) DO UPDATE SET email = excluded.email, confirmed_at = excluded.confirmed_at
            """,
            (seller_id, new_email, now),
        )
        for table in ("email_confirmation_tokens", "password_reset_tokens", "pending_account_email_changes"):
            conn.execute(f"DELETE FROM {table} WHERE seller_id = ?", (seller_id,))
        return True


def confirm_account_email(token):
    confirmed = request.method == "POST" and _confirm_email_change(token)
    invalid = request.method == "POST" and not confirmed
    response = make_response(
        render_template("confirm_account_email.html", confirmed=confirmed, invalid=invalid),
        400 if invalid else 200,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def register_routes(app):
    app.add_url_rule("/konto", view_func=account_settings, methods=["GET", "POST"])
    app.add_url_rule("/konto/bekrafta-epost/<token>", view_func=confirm_account_email, methods=["GET", "POST"])
