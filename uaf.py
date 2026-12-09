# coding=utf-8

import datetime
import sys

from flask import Flask, render_template
from flask_login import current_user

import admin_routes
import auth_routes
import event_routes
import label_routes
import post_message_routes
import post_routes
import report_routes
import sales_routes
import seller_routes
import species_routes
from auth_routes import admin_required
from database import database_connection


__author__ = 'Kristian Persson'
VERSION = "0.85"

app = Flask(__name__)
app.config.from_pyfile('config.cfg')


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
        cur.execute("SELECT hosting_association, event_name, date, description, max_registered_posts FROM auction_info")
        auction_info = cur.fetchone()
        club_name = auction_info[0]
        event_name = auction_info[1]
        event_date = auction_info[2]
        event_description = auction_info[3]
        max_auction_posts = auction_info[4]

    return render_template('index.html', event_name=event_name, club_name=club_name, event_date=event_date, event_description=event_description, max_auction_posts=max_auction_posts)


    # return redirect(url_for('list_my_posts'))


@app.route('/about')
def about():
    """
    About page
    :return:
    """
    return render_template('about.html', version=VERSION)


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


auth_routes.register_routes(app)
event_routes.register_routes(app, admin_required)
post_routes.register_routes(app, admin_required)
post_message_routes.register_routes(app, admin_required)
seller_routes.register_routes(app, admin_required)
sales_routes.register_routes(app, admin_required)
species_routes.register_routes(app, admin_required)
admin_routes.register_routes(app, admin_required)
label_routes.register_routes(app, admin_required)
report_routes.register_routes(app, admin_required)


if __name__ == '__main__':
    # Extension modules import uaf by name even when this file runs as a script.
    sys.modules["uaf"] = sys.modules[__name__]
    from application import get_application

    get_application().run(debug=True)
