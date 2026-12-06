"""Administrator email about one or more posts from the same seller."""

import secrets
from email.errors import HeaderParseError
from email.headerregistry import Address

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user
from itsdangerous import BadSignature, URLSafeTimedSerializer

from database import database_connection
from smtp_email import send_plain_text_email


def register_routes(app, admin_required):
    app.add_url_rule(
        "/posts/<int:post_id>/message",
        view_func=admin_required(post_message),
        methods=["GET", "POST"],
    )


def _serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="post-message")


def _seller_posts(conn, post_id):
    seller = conn.execute(
        """SELECT sellers.seller_id, sellers.name, sellers.email
           FROM posts JOIN sellers ON sellers.seller_id = posts.seller_id
           WHERE posts.obj_id = ? AND posts.deleted_at IS NULL""",
        (post_id,),
    ).fetchone()
    if seller is None:
        abort(404)
    posts = conn.execute(
        """SELECT obj_id,
                  COALESCE(NULLIF(TRIM(plain_name), ''), NULLIF(TRIM(scientific_name), ''), 'Post utan namn')
           FROM posts WHERE seller_id = ? AND deleted_at IS NULL ORDER BY obj_id""",
        (seller[0],),
    ).fetchall()
    return seller, posts


def _recipient_address(email):
    if not email:
        return None
    try:
        address = Address(addr_spec=email.strip())
    except (ValueError, HeaderParseError):
        return None
    return address.addr_spec if address.username and address.domain else None


def _post_selection(posts, ids):
    selected = [post for post in posts if str(post[0]) in ids]
    if not selected or len(selected) != len(ids):
        abort(400, "Välj en eller flera poster som tillhör säljaren.")
    return selected


def post_message(post_id):
    if request.method == "POST" and "confirmation" in request.form:
        return _send_confirmed_message(post_id)

    with database_connection() as conn:
        seller, posts = _seller_posts(conn, post_id)
        generation = conn.execute("SELECT generation FROM event_generation WHERE id = 1").fetchone()[0]
        history = conn.execute(
            """SELECT messages.sent_at, messages.recipient,
                      (SELECT GROUP_CONCAT(post_id, ', ')
                       FROM (SELECT post_id FROM post_message_items
                             WHERE submission_id = messages.submission_id ORDER BY post_id))
               FROM post_messages AS messages
               JOIN post_message_items ON post_message_items.submission_id = messages.submission_id
               WHERE post_message_items.post_id = ? AND messages.sent_at IS NOT NULL
                 AND (messages.event_generation = ? OR (messages.event_generation = 0 AND ? = 1))
               ORDER BY messages.sent_at DESC LIMIT 20""",
            (post_id, generation, generation),
        ).fetchall()

    recipient = _recipient_address(seller[2])
    if request.method == "POST":
        if recipient is None:
            abort(400, "Säljaren behöver en giltig e-postadress.")
        selected = _post_selection(posts, set(request.form.getlist("post_id")))
        message = request.form.get("message", "").strip()
        if not message or len(message) > 4000:
            abort(400, "Skriv ett meddelande med högst 4 000 tecken.")
        confirmation = _serializer().dumps({
            "submission": secrets.token_urlsafe(24),
            "actor": current_user.get_id(),
            "anchor": post_id,
            "event_generation": generation,
            "seller": seller[0],
            "recipient": recipient,
            "posts": [list(post) for post in selected],
            "message": message,
        })
        return render_template(
            "post_message.html", seller=seller, recipient=recipient, posts=selected,
            message=message, anchor=post_id, confirmation=confirmation,
        )

    return render_template(
        "post_message.html", seller=seller, recipient=recipient,
        posts=posts, anchor=post_id, history=history,
    )


def _send_confirmed_message(post_id):
    try:
        details = _serializer().loads(request.form["confirmation"], max_age=900)
    except BadSignature:
        abort(400, "Bekräftelsen gäller inte längre. Förhandsgranska meddelandet på nytt.")
    if details["actor"] != current_user.get_id() or details["anchor"] != post_id:
        abort(403)

    submission = details["submission"]
    with database_connection(immediate=True) as conn:
        generation = conn.execute("SELECT generation FROM event_generation WHERE id = 1").fetchone()[0]
        if details.get("event_generation") != generation:
            abort(409, "Tillfället har ändrats. Förhandsgranska meddelandet på nytt.")
        seller, available = _seller_posts(conn, post_id)
        ids = {str(post[0]) for post in details["posts"]}
        selected = _post_selection(available, ids)
        if (
            seller[0] != details["seller"]
            or _recipient_address(seller[2]) != details["recipient"]
            or [list(post) for post in selected] != details["posts"]
        ):
            abort(409, "Säljaren eller posterna har ändrats. Förhandsgranska meddelandet på nytt.")
        reserved = conn.execute(
            """INSERT INTO post_messages (submission_id, actor_id, recipient, event_generation)
               VALUES (?, ?, ?, ?) ON CONFLICT(submission_id) DO NOTHING""",
            (submission, details["actor"], details["recipient"], generation),
        )
        if reserved.rowcount != 1:
            flash("Meddelandet har redan behandlats. Se tidigare utskick innan du skickar igen.", "warning")
            return redirect(url_for("post_message", post_id=post_id))
        conn.executemany(
            "INSERT INTO post_message_items (submission_id, post_id) VALUES (?, ?)",
            [(submission, item[0]) for item in selected],
        )

    item_list = "\n".join(f"#{number} – {name}" for number, name in selected)
    body = f"{details['message']}\n\nMeddelandet gäller följande poster:\n{item_list}"
    try:
        send_plain_text_email(details["recipient"], "Meddelande om dina registrerade poster", body)
    except Exception:
        current_app.logger.exception("Kunde inte bekräfta postutskick %s", submission)
        flash("Utskicket kunde inte bekräftas. Kontrollera e-postloggen innan du skickar på nytt.", "danger")
    else:
        with database_connection() as conn:
            conn.execute(
                "UPDATE post_messages SET sent_at = CURRENT_TIMESTAMP WHERE submission_id = ?",
                (submission,),
            )
        flash("Meddelandet har skickats.", "success")
    return redirect(url_for("post_message", post_id=post_id))
