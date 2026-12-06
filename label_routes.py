"""Label downloads, server print actions and printed status routes."""

from flask import flash, make_response, redirect, request, url_for
from flask_login import current_user, login_required

import server_printing
from database import database_connection
from extra_labels import get_labels_pdf

def register_routes(app, admin_required):
    reset_printed_labels_view = admin_required(reset_printed_labels)
    labels_view_view = admin_required(labels_view)
    unprinted_labels_view = admin_required(unprinted_labels)
    labels_server_print_view = admin_required(labels_server_print)
    unprinted_labels_server_print_view = admin_required(unprinted_labels_server_print)
    my_labels_view = login_required(my_labels)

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
        pdf = get_labels_pdf(selected_id)

        response = make_response(pdf)
        response.headers['Content-Disposition'] = "attachment; filename=labels.pdf"
        response.mimetype = 'application/pdf'
        return response
    else:
        flash("Du kan inte skriva ut andras etiketter")
        return redirect(url_for('list_my_posts'))



def labels_view(selected_id=None):
    """
    Generates a downloadable pdf of labels
    :param selected_id: selected seller id or None for all sellers
    :return: pdf response
    """
    pdf = get_labels_pdf(selected_id)

    response = make_response(pdf)
    response.headers['Content-Disposition'] = "attachment; filename=labels.pdf"
    response.mimetype = 'application/pdf'
    return response



def unprinted_labels(selected_id=None):
    """
    Generates a downloadable pdf of labels
    :param selected_id: selected seller id or None for all sellers
    :return: pdf response
    """
    pdf = get_labels_pdf(selected_id, only_printed=True)

    response = make_response(pdf)
    response.headers['Content-Disposition'] = "attachment; filename=labels.pdf"
    response.mimetype = 'application/pdf'
    return response



def labels_server_print(selected_id=None):
    """
    Writes the receipt pdf on a printer connected to the server via CUPS
    :param selected_id: selected seller id or None for all sellers
    :return: Nothing
    """
    pdf = get_labels_pdf(selected_id, mark_printed=True)
    server_printing.server_print(pdf, printer="label")
    return '', 204  # empty response



def unprinted_labels_server_print(selected_id=None):
    """
    Writes the receipt pdf on a printer connected to the server via CUPS
    :param selected_id: selected seller id or None for all sellers
    :return: Nothing
    """
    pdf = get_labels_pdf(selected_id, only_printed=True, mark_printed=True)
    server_printing.server_print(pdf, printer="label")
    return '', 204  # empty response

