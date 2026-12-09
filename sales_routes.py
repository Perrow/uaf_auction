"""Auction, display and cashier views and their shared lookups."""

import time

from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from database import database_connection
from sale_corrections import mark_post_unsold
from sales_permissions import sales_required
from species_catalog import species_for_post


def register_routes(app, admin_required):
    """Register sales views with their existing URLs and endpoint names."""
    for view in (display_two, display_two_next, display_one):
        app.add_url_rule(f"/{view.__name__}", view_func=admin_required(view))
    app.add_url_rule("/auktion", view_func=sales_required(auction), methods=["GET", "POST"])
    app.add_url_rule("/loppis/senast-salda", view_func=sales_required(recent_flea_sales_view))
    app.add_url_rule("/loppis", view_func=sales_required(flea_market), methods=["GET", "POST"])
    app.add_url_rule(
        "/posts/<int:post_id>/mark-unsold",
        view_func=admin_required(mark_post_unsold), methods=["GET", "POST"],
    )

    app.add_url_rule("/json_get_type/<type_nr>", view_func=json_get_type)
    app.add_url_rule("/json/<post_id>", view_func=get_json)
    app.add_url_rule("/json/<post_id>/announcer", view_func=sales_required(announcer_post))
    app.add_url_rule("/json_get_sell_types", view_func=json_get_sell_types)
    app.add_url_rule("/json_sold", view_func=json_sold)


def display_two():
    """
    A page for displaying current and next post on an projector or something
    """
    return render_template('display_two.html')


def display_two_next():
    """
    A local companion view showing full information for the next Display two post.
    """
    return render_template('display_two_next.html')


def display_one():
    """
    A page for displaying current post on an projector or something
    """
    return render_template('display_one.html')


def auction():
    """
    Shows the auction form and updates the database with the price it sold for and the sale type
    :return:
    """
    if request.method == 'POST':
        post_id = request.form['post_id']
        action = request.form['submit']
        if post_id and action in ('Skicka', 'Osåld'):
            sold = action == 'Skicka'
            sold_on = 'auktion' if sold else 'unsold'
            price = request.form['price'] if sold else None
            with database_connection() as conn:
                updated = conn.execute(
                    """
                    UPDATE posts
                    SET sold_price = ?, sold_on = ?, time_stamp_sold = ?, sold_by = NULL
                    WHERE obj_id = ? AND payment_id IS NULL
                      AND COALESCE(sold_on, '') IN ('', 'unsold')
                    """,
                    (price, sold_on, time.strftime("%Y-%m-%d %H:%M:%S"), post_id),
                ).rowcount
                unchanged_post = None if updated else conn.execute(
                    "SELECT obj_id FROM posts WHERE obj_id = ?", (post_id,)
                ).fetchone()
            if not updated and unchanged_post is None:
                flash(f"Post {post_id} finns inte.")
            elif updated and sold:
                flash(f"Post {post_id} registrerad som såld.")
            elif not updated:
                if not sold and current_user.is_admin:
                    return redirect(url_for("mark_post_unsold", post_id=unchanged_post[0]))
                flash("Posten har redan en registrerad försäljning eller betalning.")

    sold_statistic = get_sold_statistic()
    return render_template('auktion.html', sold_statistic=sold_statistic)


def flea_market():
    """
    Handles the sale of posts at the fixed price table / fleamarket. Updates the sold post with the price and the sale type
    :return:
    """
    post_ids = request.form.getlist('post_id')
    prices = request.form.getlist('price')
    sold_items = zip(post_ids, prices)
    sale_type = "fasta bordet"
    clerk_id = current_user.get_id()

    with database_connection() as conn:
        cur = conn.cursor()
        for post_id, price in sold_items:
            if post_id != "":
                updated = cur.execute(
                    """
                    UPDATE posts
                    SET sold_price = ?, sold_on = ?, time_stamp_sold = ?, sold_by = ?
                    WHERE obj_id = ? AND payment_id IS NULL
                      AND COALESCE(sold_on, '') IN ('', 'unsold')
                    """,
                    (price, sale_type, time.strftime("%Y-%m-%d %H:%M:%S"), clerk_id, post_id),
                ).rowcount
                if updated:
                    flash(f"Post {post_id} registrerad som såld för {price} kronor.")
                else:
                    flash(f"Post {post_id} kunde inte registreras som såld.")

    sold_statistic = get_sold_statistic()
    return render_template(
        'flea_market.html', sold_statistic=sold_statistic, recent_sales=get_recent_flea_sales()
    )


def get_recent_flea_sales():
    with database_connection() as conn:
        return conn.execute(
            """
            SELECT obj_id,
                   COALESCE(NULLIF(TRIM(plain_name), ''), NULLIF(TRIM(scientific_name), ''),
                            NULLIF(TRIM(description), ''), 'Post utan namn'),
                   sold_price,
                   time_stamp_sold
            FROM posts
            WHERE sold_on = 'fasta bordet' AND sold_price IS NOT NULL
            ORDER BY time_stamp_sold DESC, obj_id DESC
            LIMIT 10
            """
        ).fetchall()


def recent_flea_sales_view():
    return render_template('_recent_flea_sales.html', recent_sales=get_recent_flea_sales())


def json_get_type(type_nr):
    """
    Returns the type for a type_id as a jsonobject. Useful for javascript to know if a sell type is an auction or a fixed price
    :param type_nr: id of seller type
    :return: a json object
    """
    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT sale_type, scientific_name_obligatory, display_scientific_name_input FROM used_types WHERE type_id=?", (type_nr,))

        columns = [d[0] for d in cur.description]
        sql_result = cur.fetchall()

        if sql_result:
            result = [dict(zip(columns, row)) for row in sql_result]
            return jsonify(result[0])
        else:
            return jsonify({"error": "id not found"})


def announcer_post(post_id):
    response = get_json(post_id, internal=True)
    response.cache_control.no_store = True
    return response


def get_json(post_id, *, internal=False):
    """
    Returns post data as a jsonobject.
    Used by the auction and fleamarket pages to fetch information about the current post
    :param post_id: id for post to retrun
    :return: json object
    """
    with database_connection() as conn:
        cur = conn.cursor()

        cur.execute("""
        SELECT posts.obj_id, sellers.name, posts.description, posts.scientific_name, posts.plain_name,
            posts.sold_on, posts.fixed_price,
            CASE WHEN posts.sold_on IS NOT 'unsold' THEN posts.sold_price END AS sold_price,
            used_types.sale_type as type, posts.minimum_price,
            posts.is_checked_in, posts.is_closed, posts.species_override_id
        FROM sellers
        INNER JOIN posts
        ON sellers.seller_id=posts.seller_id
            INNER JOIN used_types
            ON posts.type=used_types.type_id
        WHERE posts.obj_id=? """, (post_id,))

        columns = [d[0] for d in cur.description]
        sql_result = cur.fetchall()

        if sql_result:
            result = dict(zip(columns, sql_result[0]))
            override = result.pop("species_override_id")
            if result["type"] == "auction":
                species = species_for_post(result["scientific_name"], override, internal=internal)
                if species:
                    result["species"] = species
            return jsonify(result)
        else:

            return jsonify({"error": "id not found"})


def json_get_sell_types():
    """
    Returns the type for a type_id as a jsonobject. Useful for javascript to know if a sell type is an auction or a fixed price
    :return: a json object
    """
    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("""SELECT type_id, description, sale_type, scientific_name_obligatory, display_scientific_name_input FROM used_types""")

        columns = [d[0] for d in cur.description]
        sql_result = cur.fetchall()

        if sql_result:
            result = [dict(zip(columns, row)) for row in sql_result]
            return jsonify(result)
        else:
            return jsonify({"error": "id not found"})


def json_sold():
    """
    Json generation of nr of sold post at auction and fleamarket and total nr of posts, total auction and total fleamarket.
    """
    sold_stat = get_sold_statistic()
    sold_stat_dict = {"total": sold_stat[0], "total_auction": sold_stat[1], "sold_auction": sold_stat[2], "sold_auction_percent": sold_stat[3], "total_fleamarket": sold_stat[4], "sold_fleamarket": sold_stat[5], "sold_fleamarket_percent": sold_stat[6]}

    return jsonify(sold_stat_dict)


def get_sold_statistic():
    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("""SELECT "total_" || all_types.sale_type, count(posts.type) FROM posts
                      INNER JOIN all_types
                      ON posts.type=all_types.type_id
                      GROUP BY all_types.sale_type

                      UNION ALL

                      SELECT "sold_on_" || sold_on, count(sold_price) AS nr_sold FROM posts GROUP BY sold_on""")

        sql_result = cur.fetchall()
        total_auction = 0
        total_fleamarket = 0
        sold_auction = 0
        sold_fleamarket = 0
        for row in sql_result:
            if row[0] == "total_auction":
                total_auction = row[1]
            if row[0] == "sold_on_auktion":
                sold_auction = row[1]
            if row[0] == "total_fixed_price":
                total_fleamarket = row[1]
            if row[0] == "sold_on_fasta bordet":
                sold_fleamarket = row[1]
        total = total_auction + total_fleamarket
        if total_auction > 0:
            sold_auction_percent = sold_auction / float(total_auction) * 100
        else:
            sold_auction_percent = 0
        if total_fleamarket > 0:
            sold_fleamarket_percent = sold_fleamarket / float(total_fleamarket) * 100
        else:
            sold_fleamarket_percent = 0
        # result = {"total": total, "total_auction": total_auction, "sold_auction": sold_auction, "sold_auction_percent": sold_auction_percent, "total_fleamarket": total_fleamarket, "sold_fleamarket": sold_fleamarket, "sold_fleamarket_percent": sold_fleamarket_percent}
        result = [total, total_auction, sold_auction, sold_auction_percent, total_fleamarket, sold_fleamarket, sold_fleamarket_percent]
        return result
