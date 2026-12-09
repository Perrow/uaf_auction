"""Login, seller registration and account access."""

import time
from functools import wraps

import bcrypt
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user

import user_model
from admin_routes import send_email
from database import database_connection
from event_routes import is_registration_open


_CASHIER_ENDPOINTS = {
    "auction", "flea_market", "recent_flea_sales_view", "get_json", "display_state_api", "swish_qr_image",
    "cancel_flea_market_payment", "announcer_post",
    "static", "login", "logout",
}


def restrict_cashier_routes():
    if request.endpoint is None or request.endpoint in _CASHIER_ENDPOINTS:
        return None
    if current_user.is_authenticated and current_user.is_cashier:
        if request.endpoint == "index":
            return redirect(url_for("flea_market"))
        abort(403)
    return None


def register_routes(app):
    login_manager = LoginManager(app)
    login_manager.login_view = "login"
    login_manager.user_loader(load_user)
    app.before_request(restrict_cashier_routes)

    routes = (
        (('/edit_password/<seller_id>', '/edit_password'), edit_password, admin_required, ('GET', 'POST')),
        (('/register_seller',), register_seller, None, ('GET', 'POST')),
        (('/login',), login, None, ('GET', 'POST')),
        (('/logout',), logout, login_required, ('GET',)),
    )
    for urls, view, permission, methods in routes:
        protected_view = permission(view) if permission else view
        for url in urls:
            app.add_url_rule(url, view_func=protected_view, methods=methods)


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



def load_user(user_id):
    """
    Loads a user from the database identified by id
    :param user_id: user id must match the database
    :return:
    """
    print("Load_user id={}".format(user_id))
    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT name, email, isAdmin, is_cashier FROM sellers WHERE seller_id=?", (user_id,))
        result = cur.fetchone()
        if result:
            name = result[0]
            email = result[1]
            is_admin = result[2]
            if is_admin == "yes":
                is_admin = True
            else:
                is_admin = False

            return user_model.User(name, user_id, email, is_admin, is_cashier=bool(result[3]) and not is_admin)
    return None



def auth(username, password):
    """
    Authenticates a user against the database
    :param username: username same as email
    :param password: users password
    :return:
    """
    with database_connection() as conn:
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



def edit_password(seller_id=None):
    if request.method == 'POST':
        seller_id = request.form['seller_id'].strip().lower()
        password = request.form['password'].strip().encode('utf-8')
        salt = bcrypt.gensalt()
        encrypted_password = bcrypt.hashpw(password, salt)
        with database_connection() as con:
            cur = con.cursor()
            sql = 'UPDATE sellers SET password = ? WHERE seller_id = ?'
            cur.execute(sql, [encrypted_password, seller_id])
            flash("Nytt lösenord för säljare: {} sparat.".format(seller_id))
        return redirect(url_for('list_seller_actions'))
    else:
        with database_connection() as con:
            cur = con.cursor()
            cur.execute('SELECT sellers.name FROM sellers WHERE sellers.seller_id = ?', [seller_id])
            sellers = cur.fetchone()
            if sellers:
                return render_template('edit_password.html', seller_id=seller_id, name=sellers[0])
            else:
                flash("Användaren hittades inte.")
                return redirect(url_for('list_seller_actions'))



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

        with database_connection(immediate=True) as conn:
            cur = conn.cursor()
            cur.execute("SELECT email, seller_id FROM sellers WHERE lower(email)=?", (email,))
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
            return redirect(url_for('flea_market' if authed_user.is_cashier else 'index'))
        else:
            return abort(401)
    else:
        return render_template('login.html')



def logout():
    """
    Logout a user
    :return:
    """
    logout_user()
    return redirect(url_for('index'))
