"""Label downloads, server print actions and printed status routes."""

import json
import secrets
import time

from flask import flash, make_response, redirect, request, url_for
from flask_login import current_user, login_required

import server_printing
from database import database_connection
from extra_labels import get_label_document


LABEL_DOWNLOAD_TTL = 24 * 60 * 60

def register_routes(app, admin_required):
    reset_printed_labels_view = admin_required(reset_printed_labels)
    labels_view_view = admin_required(labels_view)
    unprinted_labels_view = admin_required(unprinted_labels)
    labels_server_print_view = admin_required(labels_server_print)
    unprinted_labels_server_print_view = admin_required(unprinted_labels_server_print)
    my_labels_view = login_required(my_labels)
    app.add_url_rule(
        "/confirm_label_print", view_func=admin_required(confirm_label_print), methods=["POST"],
    )

    routes = (
        ("/reset_printed_labels/<selected_id>", reset_printed_labels_view),
        ("/reset_printed_labels", reset_printed_labels_view),
        ("/my_labels/<selected_id>", my_labels_view),
        ("/my_labels", my_labels_view),
        ("/all_labels/<selected_id>", labels_view_view),
        ("/all_labels", labels_view_view),
        ("/unprinted_labels/<selected_id>", unprinted_labels_view),
        ("/unprinted_labels", unprinted_labels_view),
        ("/all_labels_print/<selected_id>", labels_server_print_view),
        ("/all_labels_print", labels_server_print_view),
        ("/unprinted_labels_print/<selected_id>", unprinted_labels_server_print_view),
        ("/unprinted_labels_print", unprinted_labels_server_print_view),
    )
    for url, view in routes:
        app.add_url_rule(url, view_func=view)


def reset_printed_labels(selected_id=None):
    """
    Writes the receipt pdf on a printer connected to the server via CUPS
    :param selected_id: selected seller id or None for all sellers
    :return: Nothing
    """
    with database_connection() as conn:
        cur = conn.cursor()
        if selected_id:
            reset_sql = 'UPDATE posts SET label_printed = "no" WHERE seller_id = ?'
            cur.execute(reset_sql, [selected_id])
            flash("Etiketter för säljare {} markerade som ej utskrivna".format(selected_id))
        else:
            reset_sql = 'UPDATE posts SET label_printed = "no"'
            cur.execute(reset_sql)
            flash('Alla etiketter markerade som ej utskrivna')
    # return '', 204  # empty response
    return redirect(request.referrer)



def my_labels(selected_id=None):
    """
    Generates a downloadable pdf of labels for the selected seller must be the current seller
    :param selected_id: user to produce labels for
    :return: pdf response
    """
    cur_id = current_user.get_id()
    if cur_id == selected_id:
        pdf, _ = get_label_document(selected_id)

        response = make_response(pdf)
        response.headers['Content-Disposition'] = "attachment; filename=labels.pdf"
        response.mimetype = 'application/pdf'
        return response
    else:
        flash("Du kan inte skriva ut andras etiketter")
        return redirect(url_for('list_my_posts'))



def _download_labels(selected_id, *, unprinted_only):
    if "mark_printed_through" in request.args:
        return "Hämta PDF-filen på nytt innan du markerar etiketterna.", 409

    pdf, post_ids = get_label_document(selected_id, only_printed=unprinted_only)
    response = make_response(pdf)
    response.headers["Content-Disposition"] = "attachment; filename=labels.pdf"
    response.headers["Cache-Control"] = "no-store"
    response.mimetype = "application/pdf"
    if post_ids:
        now = int(time.time())
        token = secrets.token_urlsafe(24)
        with database_connection() as conn:
            conn.execute("DELETE FROM label_downloads WHERE expires_at <= ?", (now,))
            conn.execute(
                "INSERT INTO label_downloads VALUES (?, ?, ?, ?)",
                (token, current_user.get_id(), json.dumps(post_ids), now + LABEL_DOWNLOAD_TTL),
            )
        response.headers["X-Label-Download-Token"] = token
    return response


def labels_view(selected_id=None):
    return _download_labels(selected_id, unprinted_only=False)


def unprinted_labels(selected_id=None):
    return _download_labels(selected_id, unprinted_only=True)


def confirm_label_print():
    token = request.form.get("download_token")
    if not token:
        return "Nedladdningsbekräftelse saknas.", 400
    with database_connection(immediate=True) as conn:
        row = conn.execute(
            "SELECT post_ids FROM label_downloads WHERE token = ? AND seller_id = ? AND expires_at > ?",
            (token, current_user.get_id(), int(time.time())),
        ).fetchone()
        if row is None:
            return "Hämta PDF-filen på nytt innan du markerar etiketterna.", 409
        conn.executemany(
            "UPDATE posts SET label_printed = 'yes' WHERE obj_id = ?",
            ((post_id,) for post_id in json.loads(row[0])),
        )
        conn.execute("DELETE FROM label_downloads WHERE token = ?", (token,))
    return "", 204


def labels_server_print(selected_id=None):
    """
    Writes the receipt pdf on a printer connected to the server via CUPS
    :param selected_id: selected seller id or None for all sellers
    :return: Nothing
    """
    pdf, _ = get_label_document(selected_id, mark_printed=True)
    server_printing.server_print(pdf, printer="label")
    return '', 204  # empty response



def unprinted_labels_server_print(selected_id=None):
    """
    Writes the receipt pdf on a printer connected to the server via CUPS
    :param selected_id: selected seller id or None for all sellers
    :return: Nothing
    """
    pdf, _ = get_label_document(selected_id, only_printed=True, mark_printed=True)
    server_printing.server_print(pdf, printer="label")
    return '', 204  # empty response

