"""Registration, seller lists and management of auction and fast-price posts."""

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from admin_routes import send_email
from database import database_connection
from event_routes import is_registration_open
from extra_labels import save_post_extra_label
from post_numbers import PostNumberExhausted
from post_permissions import can_manage_post
from post_registration import register_posts
from registration_deadline import get_seller_registration_status


def register_routes(app, admin_required):
    app.register_error_handler(PostNumberExhausted, _post_number_exhausted)
    routes = (
        (('/admin_register_many_posts',), admin_register_many_posts, admin_required, ('GET', 'POST')),
        (('/register_many_posts',), register_many_posts, login_required, ('GET', 'POST')),
        (('/list',), list_posts, None, None),
        (('/list_my_posts',), list_my_posts, login_required, None),
        (('/list_seller_posts/<seller_id>', '/list_seller_posts'), list_seller_posts, admin_required, None),
        (('/list_post_checkin/<seller_id>', '/list_post_checkin'), list_posts_checkin, admin_required, None),
        (('/delete_post/<post_id>', '/delete_post'), delete_post, login_required, None),
        (('/edit_post/<post_id>', '/edit_post'), edit_post, login_required, ('GET', 'POST')),
        (('/check_in_post/<post_id>', '/check_in_post'), check_in_post, admin_required, None),
        (('/check_out_post/<post_id>', '/check_out_post'), check_out_post, admin_required, None),
    )
    for urls, view, permission, methods in routes:
        protected_view = permission(view) if permission else view
        for url in urls:
            app.add_url_rule(url, view_func=protected_view, methods=methods)


def _post_number_exhausted(error):
    return "Nummerserien är full. Inga poster registrerades.", 409


def _selected_extra_label_indexes(row_count):
    return {index for index in range(row_count) if request.form.get(f"extra_label_{index}")}


def admin_register_many_posts():
    """
    Register many new post at the same time for another seller
    :return:
    """
    if request.method == 'POST':
        # seller_email = request.form['seller_email']
        types = request.form.getlist('type')
        scinames = request.form.getlist('sciname')
        popnames = request.form.getlist('popname')
        min_prices = request.form.getlist('min_price')
        fixed_prices = request.form.getlist('fixed_price')
        descriptions = request.form.getlist('description')
        seller_id = request.form['seller_select']

        new_items = zip(scinames, popnames, descriptions, types, min_prices, fixed_prices)
        with database_connection() as conn:
            register_posts(
                conn, seller_id, new_items, allow_unnamed=True,
                extra_label_indexes=_selected_extra_label_indexes(len(scinames)),
            )

            flash("Posterna registrerade.")

    # Fetch sale types from database, generate a select for the default sale type
    select = '<select class="selectpicker form-control" id="master_type" name="master_type">'
    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT type_id, description FROM used_types ORDER BY type_id")
        result = cur.fetchall()
        for row in result:
            tempstr = '<option value="{}">{}</option>'.format(row[0], row[1])
            select += tempstr
        # Get list of sellers
        cur.execute('SELECT seller_id, sellers.seller_id || " - " || sellers.name FROM sellers')
        sellers = cur.fetchall()

    select += '</select>'

    return render_template('admin_register_many_posts.html', select=select, sellers=sellers)



def register_many_posts():
    """
    Register many new post at the same time
    :return:
    """
    if request.method == 'POST':
        # seller_email = request.form['seller_email']
        types = request.form.getlist('type')
        scinames = request.form.getlist('sciname')
        popnames = request.form.getlist('popname')
        # quantity = request.form.getlist('quantity')
        min_prices = request.form.getlist('min_price')
        fixed_prices = request.form.getlist('fixed_price')
        descriptions = request.form.getlist('description')

        new_items = zip(scinames, popnames, descriptions, types, min_prices, fixed_prices)
        # new_items = zip(scinames, popnames, quantity, descriptions, types, min_prices, fixed_prices)

        seller_id = current_user.get_id()
        with database_connection(immediate=True) as conn:
            if not (current_user.is_admin or get_seller_registration_status(conn).is_open):
                flash("Registreringen är stängd.")
                return redirect(url_for("register_many_posts"))

            nr_posts = register_posts(
                conn, seller_id, new_items, allow_unnamed=False,
                extra_label_indexes=_selected_extra_label_indexes(len(scinames)),
            )

        flash("{} poster registrerade.".format(nr_posts))
        send_email("uaf_auction: posts registered", 'Seller no {} registered {} posts.\n {}\n {}'.format(seller_id, nr_posts, scinames, popnames))
        return redirect(url_for('list_my_posts'))

    # Fetch sale types from database, generate a select for the default sale type
    select = '<select  class="selectpicker form-control" id="master_type" name="master_type">'
    with database_connection() as conn:
        status = get_seller_registration_status(conn)
        cur = conn.cursor()
        cur.execute("SELECT type_id, description FROM used_types ORDER BY type_id")
        result = cur.fetchall()
        for row in result:
            tempstr = '<option value="{}">{}</option>'.format(row[0], row[1])
            select += tempstr
    select += '</select>'
    return render_template(
        'register_many_posts.html', select=select,
        registration_open=current_user.is_admin or status.is_open,
        registration_deadline=status.deadline_display,
    )



def list_posts():
    """Show registered posts with optional filtering and scientific name order."""
    sale_type = request.args.get("sale_type", "all")
    if sale_type not in {"auction", "fixed_price"}:
        sale_type = "all"
    sort = request.args.get("sort", "number")
    order_by = {
        "number": "posts.obj_id",
        "name_asc": "name_missing, TRIM(posts.scientific_name) COLLATE NOCASE ASC, posts.obj_id",
        "name_desc": "name_missing, TRIM(posts.scientific_name) COLLATE NOCASE DESC, posts.obj_id",
    }
    if sort not in order_by:
        sort = "number"

    with database_connection() as conn:
        registration_status = get_seller_registration_status(conn)
        counts = dict(conn.execute(
            """SELECT used_types.sale_type, COUNT(*)
               FROM posts
               LEFT JOIN used_types ON posts.type = used_types.type_id
               WHERE posts.deleted_at IS NULL
               GROUP BY used_types.sale_type"""
        ))
        limit_row = conn.execute("SELECT max_registered_posts FROM auction_info LIMIT 1").fetchone()
        max_auction_posts = limit_row[0] if limit_row else None
        # Match the registration-limit trigger, which also counts retained printed posts.
        registered_auction_posts = conn.execute(
            "SELECT COUNT(*) FROM posts JOIN used_types ON posts.type = used_types.type_id "
            "WHERE used_types.is_auction = 1"
        ).fetchone()[0]
        rows = conn.execute(
            f"""SELECT posts.obj_id, posts.scientific_name, posts.plain_name, posts.description,
                       used_types.description,
                       TRIM(COALESCE(posts.scientific_name, '')) = '' AS name_missing, used_types.sale_type, posts.sold_on
                FROM posts
                INNER JOIN used_types ON posts.type = used_types.type_id
                WHERE posts.deleted_at IS NULL AND (? = 'all' OR used_types.sale_type = ?)
                ORDER BY {order_by[sort]}""",
            (sale_type, sale_type),
        ).fetchall()

    return render_template(
        "list_all_posts.html",
        heading="Föranmält gods",
        total_posts=sum(counts.values()),
        auction_posts=counts.get("auction", 0),
        max_auction_posts=max_auction_posts,
        registered_auction_posts=registered_auction_posts,
        fixed_price_posts=counts.get("fixed_price", 0),
        registration_deadline=registration_status.deadline_display.replace(" kl. ", " ") if registration_status.deadline_display else None,
        data=rows,
        sale_type=sale_type,
        sort=sort,
    )


def list_my_posts():
    """
    Page for listing current users posts in the database
    """
    with database_connection() as conn:
        cur = conn.cursor()
        cur_id = current_user.get_id()
        print(cur_id)
        nr_posts = []
        cur.execute("SELECT  COUNT(*) FROM posts WHERE posts.seller_id=? AND posts.deleted_at IS NULL", [cur_id])
        res = cur.fetchone()
        nr_posts.append("Antal poster: {}".format(res[0]))
        cur.execute("SELECT COUNT(posts.type), used_types.sale_type from posts LEFT JOIN used_types ON posts.type = used_types.type_id WHERE posts.seller_id = ? AND posts.deleted_at IS NULL GROUP BY used_types.sale_type", [cur_id])
        res = cur.fetchall()

        for row in res:
            if row[1] == "auction":
                nr_posts.append("Auktion: {}".format(row[0]))
            if row[1] == "fixed_price":
                nr_posts.append("Fastpris: {}".format(row[0]))

        cur.execute("""SELECT  posts.obj_id, posts.scientific_name, posts.plain_name, posts.minimum_price, fixed_price, posts.description, used_types.description, posts.label_printed
        FROM posts
        INNER JOIN used_types
        ON posts.type=used_types.type_id
        WHERE posts.seller_id = ? AND posts.deleted_at IS NULL""", [cur_id])
        result = cur.fetchall()
        return render_template('list_my_posts.html', heading="Mina anmälda poster", nr_posts=nr_posts, data=result, user=cur_id, registration_open=is_registration_open(), print_labels=True)



def list_seller_posts(seller_id=None):
    """
    Page for listing a sellers posts in the database
    """
    if seller_id == None:
        print("ingen säljar id")
        return
    with database_connection() as conn:
        cur = conn.cursor()

        print("seller id", seller_id)
        nr_posts = []
        cur.execute("SELECT  COUNT(*) FROM posts WHERE posts.seller_id=? AND posts.deleted_at IS NULL", [seller_id])
        res = cur.fetchone()
        nr_posts.append("Antal poster: {}".format(res[0]))

        cur.execute("SELECT name FROM sellers WHERE seller_id = ?", [seller_id])
        res = cur.fetchone()
        seller_name = res[0]

        cur.execute("SELECT COUNT(posts.type), used_types.sale_type from posts LEFT JOIN used_types ON posts.type = used_types.type_id WHERE posts.seller_id = ? AND posts.deleted_at IS NULL GROUP BY used_types.sale_type", [seller_id])
        res = cur.fetchall()

        for row in res:
            if row[1] == "auction":
                nr_posts.append("Auktion: {}".format(row[0]))
            if row[1] == "fixed_price":
                nr_posts.append("Fastpris: {}".format(row[0]))

        cur.execute("""SELECT  posts.obj_id, posts.scientific_name, posts.plain_name, posts.minimum_price, fixed_price, posts.description, used_types.description, posts.label_printed
        FROM posts
        INNER JOIN used_types
        ON posts.type=used_types.type_id
        WHERE posts.seller_id = ? AND posts.deleted_at IS NULL""", [seller_id])
        result = cur.fetchall()
        return render_template('list_my_posts.html', heading="{} anmälda poster".format(seller_name), nr_posts=nr_posts, data=result, user=seller_id, registration_open=is_registration_open(), print_labels=False)



def list_posts_checkin(seller_id=None):
    """
    Page for listing and check in and out sellers posts in the database
    """
    if seller_id:
        with database_connection() as conn:
            cur = conn.cursor()
            list_sql = 'SELECT obj_id, scientific_name, plain_name, description, is_checked_in FROM posts WHERE seller_id=?'
            cur.execute(list_sql, [seller_id])
            result = cur.fetchall()
            return render_template('list_posts_checkin.html', data=result)



def delete_post(post_id=None):
    """Remove a post from the seller's list and retain operational records."""
    redirect_to = request.referrer or url_for("list_my_posts")
    with database_connection(immediate=True) as conn:
        if not is_registration_open(conn):
            flash("Registreringen är stängd.")
            return redirect(redirect_to)
        if not post_id:
            return redirect(redirect_to)

        post = conn.execute(
            "SELECT seller_id, label_printed, sold_on, payment_id, deleted_at FROM posts WHERE obj_id = ?",
            (post_id,),
        ).fetchone()
        if post is None:
            abort(404)
        seller_id, printed, sold_on, payment_id, deleted_at = post
        is_admin = current_user.is_admin
        if not can_manage_post(current_user.get_id(), str(seller_id), is_admin):
            flash("Du har inte rättigheter att radera den posten.")
            return redirect(redirect_to)

        if not is_admin and deleted_at is not None:
            return redirect(redirect_to)

        if not is_admin and (printed == "yes" or payment_id is not None or sold_on not in (None, "", "unsold")):
            conn.execute("UPDATE posts SET deleted_at = CURRENT_TIMESTAMP WHERE obj_id = ?", (post_id,))
        else:
            conn.execute("DELETE FROM extra_labels WHERE post_id = ?", (post_id,))
            conn.execute("DELETE FROM posts WHERE obj_id = ?", (post_id,))

    return redirect(redirect_to)


def edit_post(post_id=None):
    """
    Edits a post from the database
    """
    if request.method == 'POST':
        post_id = request.form['post_id']
        post_type = request.form['master_type']
        sciname = request.form['sciname']
        popname = request.form['popname']
        min_price = request.form['min_price']
        fixed_price = request.form['fixed_price']
        description = request.form['description']
        with database_connection(immediate=True) as conn:
            if not (current_user.is_admin or is_registration_open(conn)):
                flash("Registreringen är stängd.")
                return redirect(request.referrer or url_for("list_my_posts"))
            cur = conn.cursor()
            # Check that the current user owns the post
            cur_id = current_user.get_id()
            check_user_sql = "SELECT seller_id, label_printed FROM posts WHERE obj_id = ? AND deleted_at IS NULL"
            cur.execute(check_user_sql, [post_id])
            post = cur.fetchone()
            if post is None:
                abort(404)
            owner_id, printed = str(post[0]), post[1]
            if printed == "yes" and not current_user.is_admin and cur_id == owner_id:
                flash("Posten kan inte redigeras eftersom etiketten är utskriven.")
                return redirect(url_for("list_my_posts"))
            if can_manage_post(cur_id, owner_id, current_user.is_admin):
                edit_posts_sql = "UPDATE posts SET scientific_name=?, plain_name=?, description=?, type=?, minimum_price=?, fixed_price=? WHERE obj_id=?; "
                cur.execute(edit_posts_sql, [sciname, popname, description, post_type, min_price, fixed_price, post_id])
                save_post_extra_label(
                    conn, post_id, sciname, popname, description,
                    selected=bool(request.form.get("extra_label")),
                )
                flash("Posten uppdaterad")
                if current_user.is_admin and cur_id != owner_id:
                    return redirect(url_for('list_posts'))
                else:
                    return redirect(url_for('list_my_posts'))
            else:
                flash("Du har inte rättigheter att ändra på den posten.")
                if current_user.is_admin:
                    return redirect(url_for('list_posts'))
                else:
                    return redirect(url_for('list_my_posts'))
    else:
        if not (current_user.is_admin or is_registration_open()):
            flash("Registreringen är stängd.")
            return redirect(request.referrer or url_for("list_my_posts"))
        if post_id:
            with database_connection() as conn:
                cur = conn.cursor()
                # Check that the current user owns the post
                cur_id = current_user.get_id()
                check_user_sql = "SELECT seller_id, label_printed FROM posts WHERE obj_id = ? AND deleted_at IS NULL"
                cur.execute(check_user_sql, [post_id])
                post = cur.fetchone()
                if post is None:
                    abort(404)
                owner_id, printed = str(post[0]), post[1]
                if printed == "yes" and not current_user.is_admin and cur_id == owner_id:
                    flash("Posten kan inte redigeras eftersom etiketten är utskriven.")
                    return redirect(url_for("list_my_posts"))
                if can_manage_post(cur_id, owner_id, current_user.is_admin):
                    # Get the postdata
                    edit_posts_sql = 'SELECT obj_id, scientific_name, plain_name, description, type, COALESCE(minimum_price, ""), COALESCE(fixed_price, "") FROM posts WHERE obj_id=?'
                    cur.execute(edit_posts_sql, [post_id])
                    data = cur.fetchone()

                    # make the selectinput
                    cur_type = int(data[4])
                    cur.execute("SELECT type_id, description FROM used_types ORDER BY type_id")
                    result = cur.fetchall()
                    select = '<select  class="selectpicker form-control" id="master_type" name="master_type">'
                    for row in result:
                        if row[0] == cur_type:
                            selected = "selected"
                        else:
                            selected = ""
                        tempstr = '<option value="{}" {}>{}</option>'.format(row[0], selected, row[1])
                        select += tempstr
                    select += '</select>'

                    return render_template('edit_post.html', data=data, select=select)
                else:
                    flash("Du har inte rättigheter att ändra på den posten.")
                    if current_user.is_admin:
                        return redirect(url_for('list_all_posts'))
                    else:
                        return redirect(url_for('list_my_posts'))
        else:
            if current_user.is_admin:
                return redirect(url_for('list_posts'))
            else:
                return redirect(url_for('list_my_posts'))



def check_in_post(post_id=None):
    """
    Marks a seller as checked in at the event
    """
    with database_connection() as conn:
        cur = conn.cursor()
        if post_id:
            checkin_posts_sql = 'UPDATE posts SET is_checked_in = "yes" WHERE obj_id=?'
            cur.execute(checkin_posts_sql, [post_id])
    return redirect(request.referrer)



def check_out_post(post_id=None):
    """
    Marks a seller as not checked in at the event
    """
    with database_connection() as conn:
        cur = conn.cursor()
        if post_id:
            checkin_seller_sql = 'UPDATE posts SET is_checked_in = "no" WHERE obj_id=?'
            cur.execute(checkin_seller_sql, [post_id])
        return redirect(request.referrer)
