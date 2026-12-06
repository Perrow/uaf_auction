# coding=utf-8

from database import database_connection

import os
import sys
import time
import datetime
import bcrypt
from flask_login import LoginManager, login_required, login_user, logout_user, current_user  # , UserMixin
from flask import Flask, request, abort, redirect, url_for, render_template, flash, session  #, Response
from functools import wraps
###
from post_registration import register_posts
from post_permissions import can_manage_post
import admin_routes
from admin_routes import send_email
import sales_routes
import seller_routes
import label_routes
import report_routes
import user_model
from payment_records import SESSION_KEY as PAYMENT_SESSION_KEY


__author__ = 'Kristian Persson'

app = Flask(__name__)
app.config.from_pyfile('config.cfg')

VERSION = "0.85"

# For flask-login
lm = LoginManager()
lm.init_app(app)
lm.login_view = "login"
# lm.anonymous_user = anonymous_user.Anonymous

# *** Login and Authentication *** #


def admin_required(func):
    """
    A decorater that checks if a logged in user has admin privileges
    :param func: page that need to be checked
    :return: If user has admin privileges then the page is rendered otherwise index page is rendered
    """
    @wraps(func)
    @login_required
    def func_wrapper(*args, **kwargs):
        if current_user.is_admin:
            print(current_user.name, current_user.is_admin)
            return func(*args, **kwargs)
        else:
            flash("Du måste vara administratör för att komma åt sidan.")
            return redirect(url_for('index'))

    return func_wrapper


@lm.user_loader
def load_user(user_id):
    """
    Loads a user from the database identified by id
    :param user_id: user id must match the database
    :return:
    """
    print("Load_user id={}".format(user_id))
    with database_connection(app=app) as conn:
        cur = conn.cursor()
        cur.execute("SELECT name, email, isAdmin  FROM sellers WHERE seller_id=?", (user_id,))
        result = cur.fetchone()
        if result:
            name = result[0]
            email = result[1]
            is_admin = result[2]
            if is_admin == "yes":
                is_admin = True
            else:
                is_admin = False

            return user_model.User(name, user_id, email, is_admin)
    return None


def auth(username, password):
    """
    Authenticates a user against the database
    :param username: username same as email
    :param password: users password
    :return:
    """
    with database_connection(app=app) as conn:
        cur = conn.cursor()
        # cur.execute("SELECT id FROM users WHERE email=? and password=?", (username, password))
        cur.execute("SELECT seller_id, password FROM sellers WHERE email=? ", (username.lower(), ))
        result = cur.fetchone()
        if result:  # email is in database, check that password is correct
            if bcrypt.checkpw(password.encode('utf8'), result[1]):
                user_id = result[0]
                return load_user(user_id)
            else:
                return None
        else:
            return None

# *** Utils *** #


# *** Routes *** #


@app.route('/')
def index():
    """
    Index page
    :return:
    """
    if current_user.is_authenticated:
        print("Current user: {}".format(current_user.name))
        print("ÄR admin: {}".format(current_user.is_admin))
    else:
        print("No current user")

    with database_connection(app=app) as conn:
        cur = conn.cursor()
        cur.execute("SELECT hosting_association, event_name, date, description from auction_info")
        auction_info = cur.fetchone()
        club_name = auction_info[0]
        event_name = auction_info[1]
        event_date = auction_info[2]
        event_description = auction_info[3]

    return render_template('index.html', event_name=event_name, club_name=club_name, event_date=event_date, event_description=event_description)


@app.route('/edit_password', methods=['GET', 'POST'])
@app.route('/edit_password/<seller_id>', methods=['GET', 'POST'])
@admin_required
def edit_password(seller_id=None):
    if request.method == 'POST':
        seller_id = request.form['seller_id'].strip().lower()
        password = request.form['password'].strip().encode('utf-8')
        salt = bcrypt.gensalt()
        encrypted_password = bcrypt.hashpw(password, salt)
        with database_connection(app=app) as con:
            cur = con.cursor()
            sql = 'UPDATE sellers SET password = ? WHERE seller_id = ?'
            cur.execute(sql, [encrypted_password, seller_id])
            flash("Nytt lösenord för säljare: {} sparat.".format(seller_id))
        return redirect(url_for('list_seller_actions'))
    else:
        with database_connection(app=app) as con:
            cur = con.cursor()
            cur.execute('SELECT sellers.name FROM sellers WHERE sellers.seller_id = ?', [seller_id])
            sellers = cur.fetchone()
            if sellers:
                return render_template('edit_password.html', seller_id=seller_id, name=sellers[0])
            else:
                flash("Användaren hittades inte.")
                return redirect(url_for('list_seller_actions'))


@app.route('/register_seller', methods=['GET', 'POST'])
def register_seller():
    """
   Page for adding new sellers to the database
    :return:
    """
    if request.method == 'POST':
        name = request.form['name']
        address = request.form['address']
        email = request.form['email'].strip().lower()
        phone = request.form['phone']
        aquarium_club = request.form['aquarium_club']
        password = request.form['password'].strip().encode('utf-8')
        accept_cookies = "no"
        if request.form.get('cookies'):
            accept_cookies = "yes"
        accept_database = "no"
        if request.form.get('database'):
            accept_database = "yes"
        has_checked_in = "no"

        with database_connection(app=app) as conn:
            cur = conn.cursor()
            cur.execute("SELECT email, seller_id FROM sellers WHERE email=?", (email,))
            result = cur.fetchone()
            if result:
                return render_template('done_seller_exists.html')
            else:
                salt = bcrypt.gensalt()
                encrypted_password = bcrypt.hashpw(password, salt)
                seller_data = [name, address, email, phone, aquarium_club, encrypted_password, "no", time.strftime("%Y-%m-%d %H:%M:%S"), accept_cookies, accept_database, has_checked_in]
                cur.execute("INSERT INTO sellers (name, address, email, phone, aquarium_club, password, isAdmin, time_stamp, accepts_cookies, accepts_database, has_checked_in) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", seller_data)

                flash("Användare {} skapad.".format(name))
                send_email("uaf_auction: new seller registered", 'Seller {} with email: {} created.'.format(name, email))
            authed_user = auth(email, password)
            if authed_user:
                login_user(authed_user)

            return redirect(url_for('index'))
    else:
        return render_template('register_seller.html', registration_open=is_registration_open())


@app.route("/admin_register_many_posts", methods=['GET', 'POST'])
@admin_required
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
        with database_connection(app=app) as conn:
            register_posts(conn, seller_id, new_items, allow_unnamed=True)

            flash("Posterna registrerade.")

    # Fetch sale types from database, generate a select for the default sale type
    select = '<select class="selectpicker form-control" id="master_type" name="master_type">'
    with database_connection(app=app) as conn:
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


@app.route("/register_many_posts", methods=['GET', 'POST'])
@login_required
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
        with database_connection(app=app) as conn:
            nr_posts = register_posts(conn, seller_id, new_items, allow_unnamed=False)

            flash("{} poster registrerade.".format(nr_posts))
            send_email("uaf_auction: posts registered", 'Seller no {} registered {} posts.\n {}\n {}'.format(seller_id, nr_posts, scinames, popnames))

    # Fetch sale types from database, generate a select for the default sale type
    select = '<select  class="selectpicker form-control" id="master_type" name="master_type">'
    with database_connection(app=app) as conn:
        cur = conn.cursor()
        cur.execute("SELECT type_id, description FROM used_types ORDER BY type_id")
        result = cur.fetchall()
        for row in result:
            tempstr = '<option value="{}">{}</option>'.format(row[0], row[1])
            select += tempstr
    select += '</select>'
    return render_template('register_many_posts.html', select=select, registration_open=is_registration_open())


@app.route('/list')
def list_posts():
    """
    Page for listing all posts in the database
    """
    with database_connection(app=app) as conn:
        cur = conn.cursor()
        nr_posts = []
        cur.execute("select count(*) from posts")
        res = cur.fetchone()
        nr_posts.append("Antal poster: {}".format(res[0]))
        cur.execute("SELECT count(posts.type), used_types.sale_type from posts LEFT JOIN used_types ON posts.type = used_types.type_id group by used_types.sale_type")
        res = cur.fetchall()

        for row in res:
            if row[1] == "auction":
                nr_posts.append("Auktion: {}".format(row[0]))
            if row[1] == "fixed_price":
                nr_posts.append("Fastpris: {}".format(row[0]))

        cur.execute("""SELECT  posts.obj_id, posts.scientific_name, posts.plain_name, posts.description, used_types.description
        FROM posts
        INNER JOIN used_types
        ON posts.type=used_types.type_id""")
        result = cur.fetchall()
        return render_template('list_all_posts.html', heading="Anmälda poster", nr_posts=nr_posts, data=result)


@app.route('/list_my_posts')
@login_required
def list_my_posts():
    """
    Page for listing current users posts in the database
    """
    with database_connection(app=app) as conn:
        cur = conn.cursor()
        cur_id = current_user.get_id()
        print(cur_id)
        nr_posts = []
        cur.execute("SELECT  COUNT(*) FROM posts WHERE seller_id=?", [cur_id])
        res = cur.fetchone()
        nr_posts.append("Antal poster: {}".format(res[0]))
        cur.execute("SELECT COUNT(posts.type), used_types.sale_type from posts LEFT JOIN used_types ON posts.type = used_types.type_id WHERE seller_id = ? GROUP BY used_types.sale_type", [cur_id])
        res = cur.fetchall()

        for row in res:
            if row[1] == "auction":
                nr_posts.append("Auktion: {}".format(row[0]))
            if row[1] == "fixed_price":
                nr_posts.append("Fastpris: {}".format(row[0]))

        cur.execute("""SELECT  posts.obj_id, posts.scientific_name, posts.plain_name, posts.minimum_price, fixed_price, posts.description, used_types.description
        FROM posts
        INNER JOIN used_types
        ON posts.type=used_types.type_id
        WHERE seller_id = ?""", [cur_id])
        result = cur.fetchall()
        return render_template('list_my_posts.html', heading="Mina anmälda poster", nr_posts=nr_posts, data=result, user=cur_id, registration_open=is_registration_open(), print_labels=True)

@app.route('/list_seller_posts')
@app.route('/list_seller_posts/<seller_id>')
@admin_required
def list_seller_posts(seller_id=None):
    """
    Page for listing a sellers posts in the database
    """
    if seller_id == None:
        print("ingen säljar id")
        return
    with database_connection(app=app) as conn:
        cur = conn.cursor()

        print("seller id", seller_id)
        nr_posts = []
        cur.execute("SELECT  COUNT(*) FROM posts WHERE seller_id=?", [seller_id])
        res = cur.fetchone()
        nr_posts.append("Antal poster: {}".format(res[0]))

        cur.execute("SELECT name FROM sellers WHERE seller_id = ?", [seller_id])
        res = cur.fetchone()
        seller_name = res[0]

        cur.execute("SELECT COUNT(posts.type), used_types.sale_type from posts LEFT JOIN used_types ON posts.type = used_types.type_id WHERE seller_id = ? GROUP BY used_types.sale_type", [seller_id])
        res = cur.fetchall()

        for row in res:
            if row[1] == "auction":
                nr_posts.append("Auktion: {}".format(row[0]))
            if row[1] == "fixed_price":
                nr_posts.append("Fastpris: {}".format(row[0]))

        cur.execute("""SELECT  posts.obj_id, posts.scientific_name, posts.plain_name, posts.minimum_price, fixed_price, posts.description, used_types.description
        FROM posts
        INNER JOIN used_types
        ON posts.type=used_types.type_id
        WHERE seller_id = ?""", [seller_id])
        result = cur.fetchall()
        return render_template('list_my_posts.html', heading="{} anmälda poster".format(seller_name), nr_posts=nr_posts, data=result, user=seller_id, registration_open=is_registration_open(), print_labels=False)


@app.route('/list_post_checkin')
@app.route('/list_post_checkin/<seller_id>')
@admin_required
def list_posts_checkin(seller_id=None):
    """
    Page for listing and check in and out sellers posts in the database
    """
    if seller_id:
        with database_connection(app=app) as conn:
            cur = conn.cursor()
            list_sql = 'SELECT obj_id, scientific_name, plain_name, description, is_checked_in FROM posts WHERE seller_id=?'
            cur.execute(list_sql, [seller_id])
            result = cur.fetchall()
            return render_template('list_posts_checkin.html', data=result)


@app.route('/delete_post')
@app.route('/delete_post/<post_id>')
@login_required
def delete_post(post_id=None):
    """
    Deletes a post from the database
    """
    if is_registration_open():
        with database_connection(app=app) as conn:
            cur = conn.cursor()
            if post_id:
                # Check that the current user owns the post
                cur_id = current_user.get_id()
                check_user_sql = "SELECT seller_id FROM posts WHERE obj_id = ?"
                cur.execute(check_user_sql, [post_id])
                owner_id = str(cur.fetchone()[0])
                if can_manage_post(cur_id, owner_id, current_user.is_admin):
                    delete_posts_sql = "DELETE FROM posts WHERE obj_id=?"
                    cur.execute(delete_posts_sql, [post_id])
                else:
                    flash("Du har inte rättigheter att radera den posten.")
                    return redirect(request.referrer)
    else:
        flash("Registreringen är stängd.")
    return redirect(request.referrer)
    # return redirect(url_for('list_my_posts'))


@app.route('/edit_post', methods=['GET', 'POST'])
@app.route('/edit_post/<post_id>', methods=['GET', 'POST'])
@login_required
def edit_post(post_id=None):
    """
    Edits a post from the database
    """
    if not is_registration_open() and current_user.is_admin is False:
        flash("Registreringen är stängd.")
        # return redirect(url_for('list_posts'))
        return redirect(request.referrer)

    if request.method == 'POST':
        post_id = request.form['post_id']
        post_type = request.form['master_type']
        sciname = request.form['sciname']
        popname = request.form['popname']
        min_price = request.form['min_price']
        fixed_price = request.form['fixed_price']
        description = request.form['description']
        with database_connection(app=app) as conn:
            cur = conn.cursor()
            # Check that the current user owns the post
            cur_id = current_user.get_id()
            check_user_sql = "SELECT seller_id FROM posts WHERE obj_id = ?"
            cur.execute(check_user_sql, [post_id])
            owner_id = str(cur.fetchone()[0])
            if can_manage_post(cur_id, owner_id, current_user.is_admin):
                edit_posts_sql = "UPDATE posts SET scientific_name=?, plain_name=?, description=?, type=?, minimum_price=?, fixed_price=?, label_printed=? WHERE obj_id=?; "
                cur.execute(edit_posts_sql, [sciname, popname, description, post_type, min_price, fixed_price, "no", post_id])
                flash("Posten uppdaterad")
                if current_user.is_admin:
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
        if post_id:

            with database_connection(app=app) as conn:
                cur = conn.cursor()
                # Check that the current user owns the post
                cur_id = current_user.get_id()
                check_user_sql = "SELECT seller_id FROM posts WHERE obj_id = ?"
                cur.execute(check_user_sql, [post_id])
                owner_id = str(cur.fetchone()[0])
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


seller_routes.register_routes(app, admin_required)


@app.route('/check_in_post')
@app.route('/check_in_post/<post_id>')
@admin_required
def check_in_post(post_id=None):
    """
    Marks a seller as checked in at the event
    """
    with database_connection(app=app) as conn:
        cur = conn.cursor()
        if post_id:
            checkin_posts_sql = 'UPDATE posts SET is_checked_in = "yes" WHERE obj_id=?'
            cur.execute(checkin_posts_sql, [post_id])
    return redirect(request.referrer)


@app.route('/check_out_post')
@app.route('/check_out_post/<post_id>')
@admin_required
def check_out_post(post_id=None):
    """
    Marks a seller as not checked in at the event
    """
    with database_connection(app=app) as conn:
        cur = conn.cursor()
        if post_id:
            checkin_seller_sql = 'UPDATE posts SET is_checked_in = "no" WHERE obj_id=?'
            cur.execute(checkin_seller_sql, [post_id])
        return redirect(request.referrer)


sales_routes.register_routes(app, admin_required)


@app.route("/create_event", methods=['GET', 'POST'])
@admin_required
def create_event():
    """
    Empties the database and inserts the information for the new event and an admin user.
    :return:
    """
    if request.method == 'POST':

        hosting_association = request.form['hosting_association']
        hosting_association_abrv = request.form['hosting_association_abrv']
        city = request.form['city']
        event_name = request.form['event_name']
        date = request.form['date']
        year = date[:4]
        commission = float(request.form['commission']) / 100
        extra_label_fee = max(0, float(request.form.get('extra_label_fee', 0) or 0))
        event_description = request.form['event_description']

        admin_name = request.form['admin_name']
        admin_address = request.form['admin_address']
        admin_email = request.form['admin_email']
        admin_phone = request.form['admin_phone']
        admin_aquarium_club = request.form['admin_aquarium_club']
        admin_password = request.form['admin_password']
        admin_accept_cookies = "no"
        if request.form.get('cookies'):
            admin_accept_cookies = "yes"
        admin_accept_database = "no"
        if request.form.get('database'):
            admin_accept_database = "yes"
        selected_types = request.form.getlist('type')

        salt = bcrypt.gensalt()
        encrypted_password = bcrypt.hashpw(admin_password.encode("utf-8"), salt)
        admin_data = [admin_name, admin_address, admin_email, admin_phone, admin_aquarium_club, "yes", encrypted_password, time.strftime("%Y-%m-%d %H:%M:%S"), admin_accept_cookies, admin_accept_database, "no", "no"]

        with database_connection(app=app, immediate=True) as conn:
            cur = conn.cursor()
            event_tables = (
                "extra_labels", "password_reset_tokens", "email_confirmation_tokens",
                "seller_email_confirmation", "posts", "payments", "sellers",
                "used_types", "auction_info",
            )
            for table in event_tables:
                cur.execute(f"DELETE FROM {table}")
            cur.execute("DELETE FROM sqlite_sequence WHERE name IN ('sellers', 'posts')")
            cur.execute(
                """INSERT INTO display_state (id, post_id, updated_at)
                   VALUES (1, NULL, ?)
                   ON CONFLICT(id) DO UPDATE SET post_id = NULL, updated_at = excluded.updated_at""",
                [time.strftime("%Y-%m-%d %H:%M:%S")],
            )

            auction_info = [hosting_association, hosting_association_abrv, city, event_name, year, date, commission, event_description, extra_label_fee]
            cur.execute("INSERT INTO auction_info (hosting_association, hosting_association_abrv, city, event_name, year, date, commission, description, extra_label_fee) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)", auction_info)

            sql = "SELECT type_id, description, sale_type, scientific_name_obligatory, display_scientific_name_input, is_auction FROM all_types WHERE type_id in ({})".format(", ".join(["?"] * len(selected_types)))
            cur.execute(sql, selected_types)
            selected_types_data = cur.fetchall()
            cur.executemany("INSERT INTO used_types (type_id, description, sale_type, scientific_name_obligatory, display_scientific_name_input, is_auction) VALUES(?, ?, ?, ?, ?, ?)", selected_types_data)

            cur.execute("INSERT INTO sellers (name, address, email, phone, aquarium_club, isAdmin, password, time_stamp, accepts_cookies, accepts_database, has_checked_in, is_closed) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", admin_data)
        session.pop(PAYMENT_SESSION_KEY, None)
        flash("Ny databas skapad.")
        return render_template('index.html')
    else:
        with database_connection(app=app) as conn:
            cur = conn.cursor()
            cur.execute(""" SELECT type_id, description FROM all_types""")
            all_types = cur.fetchall()
            # Fetch association information
            cur.execute("SELECT hosting_association, hosting_association_abrv, city, event_name, commission, description FROM auction_info")
            association_info = cur.fetchone()
            if association_info:
                hosting_association = association_info[0]
                hosting_association_abrv = association_info[1]
                city = association_info[2]
                event_name = association_info[3]
                commission = association_info[4] * 100
                event_description = association_info[5]
            else:
                hosting_association = None
                hosting_association_abrv = None
                city = None
                event_name = None
                commission = 20
                event_description = None
        return render_template('create_event.html', all_types=all_types, hosting_association=hosting_association, hosting_association_abrv=hosting_association_abrv, city=city, event_name=event_name, commission=commission, event_description=event_description)


@app.route("/edit_event", methods=['GET', 'POST'])
@admin_required
def edit_event():
    """
    Shows an prefilled form with the current info for the event
    :return:
    """
    if request.method == 'POST':

        hosting_association = request.form['hosting_association']
        hosting_association_abrv = request.form['hosting_association_abrv']
        city = request.form['city']
        event_name = request.form['event_name']
        date = request.form['date']
        year = date[:4]
        commission = float(request.form['commission']) / 100
        extra_label_fee = max(0, float(request.form.get('extra_label_fee', 0) or 0))
        event_description = request.form['event_description']

        selected_types = request.form.getlist('type')

        with database_connection(app=app) as conn:
            cur = conn.cursor()
            cur.execute("SELECT registration_open, max_registered_posts FROM auction_info")
            registration_open, max_registered_posts = cur.fetchone()
            cur.execute('DELETE FROM auction_info')
            auction_info = [hosting_association, hosting_association_abrv, city, event_name, year, date, commission, event_description, registration_open, extra_label_fee, max_registered_posts]

            cur.execute("INSERT INTO auction_info (hosting_association, hosting_association_abrv, city, event_name, year, date, commission, description, registration_open, extra_label_fee, max_registered_posts) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", auction_info)

            cur.execute('DELETE FROM used_types')
            sql = "SELECT type_id, description, sale_type, scientific_name_obligatory, display_scientific_name_input, is_auction FROM all_types WHERE type_id in ({})".format(", ".join(["?"] * len(selected_types)))
            cur.execute(sql, selected_types)
            selected_types_data = cur.fetchall()
            cur.executemany("INSERT INTO used_types (type_id, description, sale_type, scientific_name_obligatory, display_scientific_name_input, is_auction) VALUES(?, ?, ?, ?, ?, ?)", selected_types_data)

            conn.commit()

            flash("Databasen uppdaterad.")
        return render_template('index.html')
    else:
        with database_connection(app=app) as conn:
            cur = conn.cursor()
            cur.execute('SELECT type_id, description FROM all_types')
            all_types = cur.fetchall()
            cur.execute('SELECT type_id FROM used_types')
            used_types_tuples = cur.fetchall()
            used_types = [x[0] for x in used_types_tuples]
            cur.execute('SELECT hosting_association, hosting_association_abrv, city, event_name, date, commission, description, COALESCE(extra_label_fee, 0) FROM auction_info')
            auction_info = cur.fetchone()
            auction_info = list(auction_info)
            auction_info[5] = auction_info[5] * 100
        return render_template('edit_event.html', all_types=all_types, auction_info=auction_info, used_types=used_types)


@app.route('/about')
def about():
    """
    About page
    :return:
    """
    return render_template('about.html', version=VERSION)


def is_registration_open():
    """
    Checks if registration is open
    :return: True if open, False if closed.
    """
    with database_connection(app=app) as conn:
        cur = conn.cursor()
        cur.execute("SELECT registration_open FROM auction_info")
        result = cur.fetchone()
        print("registration_open: ".format(result[0]))
        if result[0] == "yes":
            registration_open = True
        else:
            registration_open = False
    return registration_open


@app.route('/open_close_registration', methods=['GET', 'POST'])
@admin_required
def open_close_registration():
    """
    Open or close registration
    :return:
    """
    if request.method == 'POST':
        close_registration_button = request.form.get('close_registration_button', None)
        open_registration_button = request.form.get('open_registration_button', None)
        open_close = ""
        if close_registration_button is not None:
            flash("Föranmälan är: {}".format("stängd"))
            open_close = "no"
        if open_registration_button is not None:
            flash("Föranmälan är: {}".format("öppen"))
            open_close = "yes"
        with database_connection(app=app) as conn:
            cur = conn.cursor()
            cur.execute("UPDATE auction_info SET registration_open = ?", [open_close])
            conn.commit()

        return redirect(url_for('index'))
    else:
        return render_template('open_close_registration.html', registration_open=is_registration_open())


admin_routes.register_routes(app, admin_required)


@app.route('/plot_registration')
@admin_required
def plot_registration():
        """
        Plots a diagram showing the number of registations per day
        :return: webpage
        """
        with database_connection(app=app) as conn:
            cur = conn.cursor()
            cur.execute('SELECT substr(time_stamp_registration, 0, 11) AS date, count(*)  FROM posts GROUP BY date  ORDER BY date ASC')
            res = cur.fetchall()

            first_date = datetime.datetime.strptime(res[0][0], "%Y-%m-%d").date() + datetime.timedelta(days=-1)
            last_date = datetime.datetime.strptime(res[-1][0], "%Y-%m-%d").date() + datetime.timedelta(days=1)

            # Compile plot data in csv format that are injected into the script part of the template
            plot_data = '"Datum,Antal\\n"+\n'
            plot_data += '"{},\\n"+\n'.format(first_date)  # Buffert to avoid half a bar
            for row in res:
                plot_data += '"{},{}\\n"+\n'.format(row[0], row[1])
            plot_data += '"{},\\n"+\n'.format(last_date)   # Buffert to avoid half a bar
            plot_data = plot_data[:-3] + '",'

        return render_template('plot_registration.html', plot_data=plot_data)


@app.route('/plot_sales')
@admin_required
def plot_sales():
        """
        Plots diagrams showing the number of sales per minute
        :return: webpage
        """
        with database_connection(app=app) as conn:
            cur = conn.cursor()

            cur.execute("""SELECT substr(posts.time_stamp_sold,0,17) as time, count(posts.obj_id) FROM posts
                           WHERE posts.time_stamp_sold IS NOT NULL AND posts.sold_on = "fasta bordet"
                           GROUP BY substr(posts.time_stamp_sold,0,17)
                           ORDER BY time asc""")
            res = cur.fetchall()

            # Compile plot data in csv format that are injected into the script part of the template
            plot_data_fleamarket = '"Datum,Antal\\n"+\n'
            plot_data_auction = '"Datum,Antal\\n"+\n'
            if res:
                first = res[0][0]
                last = res[-1][0]
                for row in res:
                    plot_data_fleamarket += '"{},{}\\n"+\n'.format(row[0], row[1])
                plot_data_fleamarket = plot_data_fleamarket[:-3] + '",'

                cur.execute("""SELECT substr(posts.time_stamp_sold,0,17) as time, count(posts.obj_id) FROM posts
                               WHERE posts.time_stamp_sold IS NOT NULL AND posts.sold_on = "auktion"
                               GROUP BY substr(posts.time_stamp_sold,0,17)
                               ORDER BY time asc""")
                res = cur.fetchall()

                # Compile plot data in csv format that are injected into the script part of the template
                plot_data_auction += '"{},\\n"+\n'.format(first)
                for row in res:
                    plot_data_auction += '"{},{}\\n"+\n'.format(row[0], row[1])
                plot_data_auction += '"{},\\n"+\n'.format(last)
                plot_data_auction = plot_data_auction[:-3] + '",'

        return render_template('plot_sales.html', plot_data_auction=plot_data_auction, plot_data_fleamarket=plot_data_fleamarket)


# *** JSON *** #


# *** PDF Generation *** #


# *** User handling *** #


@app.route('/login', methods=['GET', 'POST'])
def login():
    """
    Login of user
    :return:
    """
    if request.method == 'POST':
        logout_user()
        username = request.form['username'].strip().lower()
        password = request.form['password'].strip()

        authed_user = auth(username, password)
        if authed_user:
            login_user(authed_user)
            flash('Inloggad.')
            return redirect(url_for('index'))
        else:
            return abort(401)
    else:
        return render_template('login.html')


@app.route("/logout", methods=["GET"])
@login_required
def logout():
    """
    Logout a user
    :return:
    """
    logout_user()
    return redirect(url_for('index'))

# *** ERROR handling *** #


@app.errorhandler(404)
def page_not_found(error):
    """
    Route for non existing pages
    """
    print(error)
    return render_template('page_not_found.html'), 404


@app.errorhandler(401)
def page_not_found(error):
    """
    Page not found
    :param error:
    :return:
    """
    print(error)
    return render_template('login_failed.html'), 401


label_routes.register_routes(app, admin_required)
report_routes.register_routes(app, admin_required)


if __name__ == '__main__':
    # Extension modules import uaf by name even when this file runs as a script.
    sys.modules["uaf"] = sys.modules[__name__]
    from application import get_application

    get_application().run(debug=True)
