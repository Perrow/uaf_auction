# coding=utf-8

"""Password reset by time-limited, single-use email token."""

from database import database_connection

import hashlib
import secrets
import time

import bcrypt
from flask import current_app, flash, redirect, render_template, request, url_for

from smtp_email import send_plain_text_email


TOKEN_LIFETIME_SECONDS = 60 * 60


def _token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _send_reset_email(recipient, reset_url):
    body = (
        "Du har begärt att återställa lösenordet till ditt konto.\n\n"
        "Öppna länken nedan för att välja ett nytt lösenord. "
        "Länken gäller i en timme och kan bara användas en gång.\n\n"
        "{}\n\n"
        "Om du inte begärde återställningen kan du ignorera detta meddelande."
        .format(reset_url)
    )
    send_plain_text_email(recipient, "Återställ lösenord", body)


def _create_reset_token(seller_id, email):
    token = secrets.token_urlsafe(32)
    now = int(time.time())

    with database_connection(immediate=True) as conn:
        row = conn.execute("SELECT email FROM sellers WHERE seller_id = ?", (seller_id,)).fetchone()
        if row is None or row[0] != email:
            return None
        conn.execute(
            """
            INSERT INTO password_reset_tokens
                (token_hash, seller_id, created_at, expires_at, used_at)
            VALUES (?, ?, ?, ?, NULL)
            """,
            [_token_hash(token), seller_id, now, now + TOKEN_LIFETIME_SECONDS],
        )

        # Old unused tokens for the same account should no longer work.
        conn.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = ?
            WHERE seller_id = ?
              AND token_hash <> ?
              AND used_at IS NULL
            """,
            [now, seller_id, _token_hash(token)],
        )

    return token


def _get_valid_token(token):
    now = int(time.time())
    with database_connection() as conn:
        return conn.execute(
            """
            SELECT token_hash, seller_id
            FROM password_reset_tokens
            WHERE token_hash = ?
              AND used_at IS NULL
              AND expires_at >= ?
            """,
            [_token_hash(token), now],
        ).fetchone()


def _reset_password(token, password):
    token_hash = _token_hash(token)
    now = int(time.time())
    encrypted_password = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(),
    )

    with database_connection(timeout=30, immediate=True) as conn:
        row = conn.execute(
            """
            SELECT seller_id
            FROM password_reset_tokens
            WHERE token_hash = ?
              AND used_at IS NULL
              AND expires_at >= ?
            """,
            [token_hash, now],
        ).fetchone()

        if row is None:
            conn.rollback()
            return False

        seller_id = row[0]
        updated = conn.execute(
            "UPDATE sellers SET password = ? WHERE seller_id = ?",
            [encrypted_password, seller_id],
        )
        if updated.rowcount != 1:
            conn.rollback()
            return False

        conn.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = ?
            WHERE seller_id = ?
              AND used_at IS NULL
            """,
            [now, seller_id],
        )
        return True


def register_routes(app):
    """Register password-reset routes and token storage."""
    if "forgot_password" not in app.view_functions:
        @app.route("/forgot_password", methods=["GET", "POST"])
        def forgot_password():
            if request.method == "POST":
                email = request.form.get("email", "").strip().lower()

                with database_connection() as conn:
                    row = conn.execute(
                        "SELECT seller_id, email FROM sellers WHERE lower(email) = ?",
                        [email],
                    ).fetchone()

                token = _create_reset_token(*row) if row is not None else None
                if token:
                    reset_url = url_for(
                        "reset_password",
                        token=token,
                        _external=True,
                    )
                    try:
                        _send_reset_email(row[1], reset_url)
                    except Exception as error:
                        # Keep the public response identical whether the account
                        # exists or email delivery succeeds.
                        current_app.logger.error(
                            "Kunde inte skicka lösenordsåterställning: %s",
                            error,
                        )

                return render_template("forgot_password_sent.html")

            return render_template("forgot_password.html")

    if "reset_password" not in app.view_functions:
        @app.route("/reset_password/<token>", methods=["GET", "POST"])
        def reset_password(token):
            if _get_valid_token(token) is None:
                return render_template("reset_password_invalid.html"), 400

            if request.method == "POST":
                password = request.form.get("password", "")
                password_confirm = request.form.get("password_confirm", "")

                if not password:
                    flash("Ange ett nytt lösenord.")
                    return render_template("reset_password.html", token=token)

                if password != password_confirm:
                    flash("Lösenorden är inte lika.")
                    return render_template("reset_password.html", token=token)

                if not _reset_password(token, password):
                    return render_template("reset_password_invalid.html"), 400

                flash("Lösenordet är ändrat. Du kan nu logga in.")
                return redirect(url_for("login"))

            return render_template("reset_password.html", token=token)
