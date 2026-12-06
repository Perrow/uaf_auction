"""Seller administration routes for the auction application."""

from flask import abort, redirect, render_template, request, url_for
from flask_login import current_user

from database import database_connection


def register_routes(app, admin_required):
    """Keep the original endpoint names and both forms of the action URLs."""
    app.add_url_rule("/cashier/<seller_id>", view_func=admin_required(set_cashier_role), methods=["POST"])
    for view in (list_seller_actions, list_seller_checkin, list_seller_info):
        app.add_url_rule(f"/{view.__name__}", view_func=admin_required(view))

    for view in (
        delete_seller,
        check_in_seller,
        check_out_seller,
        close_seller,
        unclose_seller,
        make_admin,
        demote_admin,
    ):
        protected_view = admin_required(view)
        app.add_url_rule(f"/{view.__name__}/<seller_id>", view_func=protected_view)
        app.add_url_rule(f"/{view.__name__}", view_func=protected_view)


def list_seller_actions():
    """
    Page for listing all sellers in the database
    """

    with database_connection() as conn:
        cur = conn.cursor()
        sql = """SELECT sellers.name, sellers.address, sellers.email, sellers.phone, sellers.aquarium_club, count(posts.obj_id) as num_posts, cast(sellers.seller_id as text), isAdmin, sellers.seller_id, is_cashier FROM sellers
                 LEFT JOIN posts ON sellers.seller_id=posts.seller_id GROUP BY sellers.seller_id;"""
        cur.execute(sql)
        result = cur.fetchall()
    return render_template('list_seller_actions.html', data=result)


def list_seller_checkin():
    """
    Page for listing all sellers in the database
    """

    with database_connection() as conn:
        cur = conn.cursor()
        sql = """SELECT cast(sellers.seller_id as text), sellers.name, count(posts.obj_id) as num_posts,
                    has_checked_in, sellers.is_closed FROM sellers
                 LEFT JOIN posts ON sellers.seller_id=posts.seller_id GROUP BY sellers.seller_id;"""
        cur.execute(sql)
        result = cur.fetchall()
    return render_template('list_seller_checkin.html', data=result)


def list_seller_info():
    """
    Page for listing all sellers in the database
    """

    with database_connection() as conn:
        cur = conn.cursor()
        sql = """SELECT sellers.name, sellers.address, sellers.email, sellers.phone, sellers.aquarium_club, count(posts.obj_id) as num_posts, cast(sellers.seller_id as text), isAdmin, sellers.seller_id FROM sellers
                 LEFT JOIN posts ON sellers.seller_id=posts.seller_id GROUP BY sellers.seller_id;"""
        cur.execute(sql)
        result = cur.fetchall()
    return render_template('list_seller_info.html', data=result)


def delete_seller(seller_id=None):
    """
    Deletes a seller from the database
    """
    with database_connection() as conn:
        cur = conn.cursor()
        if seller_id:
            delete_seller_sql = "DELETE FROM sellers WHERE seller_id=?"
            cur.execute(delete_seller_sql, [seller_id])
            delete_posts_sql = "DELETE FROM posts WHERE seller_id=?"
            cur.execute(delete_posts_sql, [seller_id])
    return redirect(url_for('list_seller_actions'))


def check_in_seller(seller_id=None):
    """
    Marks a seller as checked in at the event
    """
    with database_connection() as conn:
        cur = conn.cursor()
        if seller_id:
            checkin_seller_sql = 'UPDATE sellers SET has_checked_in = "yes" WHERE seller_id=?'
            cur.execute(checkin_seller_sql, [seller_id])
            checkin_posts_sql = 'UPDATE posts SET is_checked_in = "yes" WHERE seller_id=?'
            cur.execute(checkin_posts_sql, [seller_id])
    return redirect(url_for('list_seller_checkin'))


def check_out_seller(seller_id=None):
    """
    Marks a seller as not checked in at the event
    """
    with database_connection() as conn:
        cur = conn.cursor()
        if seller_id:
            checkin_seller_sql = 'UPDATE sellers SET has_checked_in = "no" WHERE seller_id=?'
            cur.execute(checkin_seller_sql, [seller_id])
            checkin_posts_sql = 'UPDATE posts SET is_checked_in = "no" WHERE seller_id=?'
            cur.execute(checkin_posts_sql, [seller_id])
    return redirect(url_for('list_seller_checkin'))


def close_seller(seller_id=None):
    """
    Marks a seller as closed at the event. ie left early for some reason,
    """
    print("Close seller")
    with database_connection() as conn:
        cur = conn.cursor()
        if seller_id:
            checkin_posts_sql = 'UPDATE posts SET is_closed = "yes" WHERE seller_id=?'
            cur.execute(checkin_posts_sql, [seller_id])
            checkin_seller_sql = 'UPDATE sellers SET is_closed = "yes" WHERE seller_id=?'
            cur.execute(checkin_seller_sql, [seller_id])
    return redirect(request.referrer)


def unclose_seller(seller_id=None):
    """
    Marks a seller as not closed at the event. FOr correcting closed sellers.
    """
    with database_connection() as conn:
        cur = conn.cursor()
        if seller_id:
            checkin_posts_sql = 'UPDATE posts SET is_closed = "no" WHERE seller_id=?'
            cur.execute(checkin_posts_sql, [seller_id])
            checkin_seller_sql = 'UPDATE sellers SET is_closed = "no" WHERE seller_id=?'
            cur.execute(checkin_seller_sql, [seller_id])
    return redirect(request.referrer)


def make_admin(seller_id=None):
    """
    Makes a seller admin
    """
    with database_connection() as conn:
        cur = conn.cursor()
        if seller_id:
            make_admin_sql = "UPDATE sellers SET isAdmin = 'yes', is_cashier = 0 WHERE seller_id=?"
            cur.execute(make_admin_sql, [seller_id])
    return redirect(url_for('list_seller_actions'))


def demote_admin(seller_id=None):
    """Revoke another seller's administrator role."""
    if seller_id:
        actor_id = current_user.get_id()
        with database_connection() as conn:
            conn.execute(
                """
                UPDATE sellers
                SET isAdmin = 'no'
                WHERE seller_id = ? AND seller_id <> ?
                  AND EXISTS (
                      SELECT 1 FROM sellers WHERE seller_id = ? AND isAdmin = 'yes'
                  )
                """,
                (seller_id, actor_id, actor_id),
            )
    return redirect(url_for('list_seller_actions'))



def set_cashier_role(seller_id):
    role = request.form.get("cashier")
    if role not in {"0", "1"}:
        abort(400)
    with database_connection() as conn:
        conn.execute(
            "UPDATE sellers SET is_cashier = ? WHERE seller_id = ? AND COALESCE(isAdmin, 'no') <> 'yes'",
            (int(role), seller_id),
        )
    return redirect(url_for("list_seller_actions"))
