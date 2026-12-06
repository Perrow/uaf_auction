"""Auction event management and registration settings."""

import time

import bcrypt
from flask import flash, redirect, render_template, request, session, url_for

from database import database_connection
from payment_records import SESSION_KEY as PAYMENT_SESSION_KEY


def register_routes(app, admin_required):
    routes = (
        (('/create_event',), create_event, admin_required, ('GET', 'POST')),
        (('/edit_event',), edit_event, admin_required, ('GET', 'POST')),
        (('/open_close_registration',), open_close_registration, admin_required, ('GET', 'POST')),
    )
    for urls, view, permission, methods in routes:
        protected_view = permission(view) if permission else view
        for url in urls:
            app.add_url_rule(url, view_func=protected_view, methods=methods)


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

        with database_connection(immediate=True) as conn:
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
        with database_connection() as conn:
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

        with database_connection() as conn:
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
        with database_connection() as conn:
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



def is_registration_open():
    """
    Checks if registration is open
    :return: True if open, False if closed.
    """
    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT registration_open FROM auction_info")
        result = cur.fetchone()
        print("registration_open: ".format(result[0]))
        if result[0] == "yes":
            registration_open = True
        else:
            registration_open = False
    return registration_open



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
        with database_connection() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE auction_info SET registration_open = ?", [open_close])
            conn.commit()

        return redirect(url_for('index'))
    else:
        return render_template('open_close_registration.html', registration_open=is_registration_open())
