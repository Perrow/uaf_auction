"""Reports and receipts for auction administrators."""

from flask import flash, make_response, redirect, render_template, request, url_for
from flask_login import current_user

import list_shorter
import make_clerk_receipt_pdf
import make_compilation_pdf
import make_economic_report_pdf
import make_receipt_pdf
import make_wall_list_pdf
import server_printing
from auction_finance import calculate_commission, calculate_seller_settlement, get_seller_extra_label_fees
from database import database_connection

def register_routes(app, admin_required):
    reports_view = admin_required(reports)
    economic_report_view_view = admin_required(economic_report_view)
    economic_report_server_print_view = admin_required(economic_report_server_print)
    clerk_receipt_view_view = admin_required(clerk_receipt_view)
    clerk_receipt_server_print_view = admin_required(clerk_receipt_server_print)
    wall_list_view_view = admin_required(wall_list_view)
    wall_list_server_print_view = admin_required(wall_list_server_print)
    compilation_view_view = admin_required(compilation_view)
    compilation_view_checked_view = admin_required(compilation_view_checked)
    compilation_server_print_view = admin_required(compilation_server_print)
    compilation_server_print_checked_view = admin_required(compilation_server_print_checked)
    receipt_view_view = admin_required(receipt_view)
    receipt_server_print_view = admin_required(receipt_server_print)

    routes = (
        ("/reports", reports_view),
        ("/economic_report_view", economic_report_view_view),
        ("/economic_report_print", economic_report_server_print_view),
        ("/clerk_receipt_view", clerk_receipt_view_view),
        ("/clerk_receipt_server_print", clerk_receipt_server_print_view),
        ("/wall_list_view", wall_list_view_view),
        ("/wall_list_print", wall_list_server_print_view),
        ("/compilation_view/<selected_id>", compilation_view_view),
        ("/compilation_view", compilation_view_view),
        ("/compilation_view_checked", compilation_view_checked_view),
        ("/compilation_print/<selected_id>", compilation_server_print_view),
        ("/compilation_print", compilation_server_print_view),
        ("/compilation_print_checked", compilation_server_print_checked_view),
        ("/receipt/<selected_id>", receipt_view_view),
        ("/receipt", receipt_view_view),
        ("/receipt_print/<selected_id>", receipt_server_print_view),
        ("/receipt_print", receipt_server_print_view),
    )
    for url, view in routes:
        app.add_url_rule(url, view_func=view)


def reports():
    """
    Reports page
    :return:
    """
    return render_template('reports.html')



def get_auction_info():
    """
    Extract the auction info from the database
    :return: club_name, club_short_name, event_name, event_date, event_city, commision
    """

    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT hosting_association, hosting_association_abrv, event_name, date, city, commission FROM auction_info")
        auction_info = cur.fetchone()
        club_name = auction_info[0]
        club_short_name = auction_info[1]
        event_name = auction_info[2]
        event_date = auction_info[3]
        event_city = auction_info[4]
        commision = auction_info[5]
        return club_name, club_short_name, event_name, event_date, event_city, commision



def economic_report_view(selected_id=None):
    """
    Generates a downloadable pdf of seller receipts
    :param selected_id: selected seller id or None for all sellers
    :return: pdf response
    """
    pdf = get_economic_report_pdf()

    response = make_response(pdf)
    response.headers['Content-Disposition'] = "attachment; filename=economic_report.pdf"
    response.mimetype = 'application/pdf'
    return response



def economic_report_server_print(selected_id=None):
    """
    Writes the compilation pdf on a printer connected to the server via CUPS
    :param selected_id: selected seller id or None for all sellers
    :return: Nothing
    """
    pdf = get_economic_report_pdf()
    server_printing.server_print(pdf, printer="paper")
    return '', 204  # empty response



def get_economic_report_pdf():
    """
    Generates a pdf of the economic report
    :return: a pdf as a cStringIO object
    """
    data = []
    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT hosting_association, hosting_association_abrv, event_name, date, city, commission from auction_info")
        auction_info = cur.fetchone()
        club_name = auction_info[0]
        club_short_name = auction_info[1]
        event_name = auction_info[2]
        event_date = auction_info[3]
        event_city = auction_info[4]
        commision = auction_info[5]

        economic_pdf = make_economic_report_pdf.EconomicReport(event_name, club_name, club_short_name, event_date, event_city)

        cur.execute("SELECT DISTINCT seller_id, name, aquarium_club FROM sellers")
        sellers = cur.fetchall()

        for seller in sellers:
            seller_id = seller[0]
            seller_name = seller[1]
            club = seller[2]

            # Get sold total sum and count sold posts
            cur.execute("SELECT sum(sold_price), count(sold_price) FROM posts WHERE seller_id=? AND sold_price>0 AND sold_on IS NOT 'unsold'", [seller_id])
            sold = cur.fetchone()
            try:
                tot_sold = int(sold[0])
            except TypeError:
                tot_sold = 0
            count_sold = sold[1]

            extra_label_fees = get_seller_extra_label_fees(conn, seller_id)

            # Include sellers that either sold something or have extra-label fees.
            if tot_sold <= 0 and extra_label_fees <= 0:
                continue

            to_society, charged_extra_label_fee, to_seller = calculate_seller_settlement(
                tot_sold, commision, extra_label_fees
            )

            cur.execute("SELECT  count(*) FROM posts WHERE seller_id=?", [seller_id])
            tot_nr_posts = cur.fetchone()[0]

            cur.execute(""" Select posts.seller_id, posts.type, sum(posts.sold_price), posts.sold_on, used_types.description FROM posts
                            LEFT JOIN used_types on used_types.type_id=posts.type
                            WHERE posts.seller_id=? AND sold_price>0 AND posts.sold_on IS NOT 'unsold'
                            GROUP BY type, sold_on
                            ORDER BY posts.sold_on ASC""", [seller_id])
            sold_stats = cur.fetchall()

            sold_stat_data = [['Kategori', 'Summa', 'Sålt på']]
            if sold_stats:
                for sold_stat in sold_stats:
                    sold_stat_data.append([sold_stat[4], int(sold_stat[2]), sold_stat[3], ""])
            else:
                sold_stat_data.append(["", "", "", ""])

            data.append([
                seller_id,
                seller_name,
                club,
                tot_sold,
                to_society,
                to_seller,
                tot_nr_posts,
                count_sold,
                sold_stat_data,
                charged_extra_label_fee,
            ])

        # Summation for the whole auction and flea market
        # Get the total number of registered posts and for auction and fleamarket
        cur.execute(""" SELECT used_types.sale_type, count(posts.obj_id) as antal FROM posts
                        LEFT JOIN used_types
                        ON posts.type=used_types.type_id
                        GROUP BY used_types.sale_type
                    """)
        res = cur.fetchall()
        tot_nr_posts = 0
        stat = {}
        for row in res:
            tot_nr_posts += row[1]
            key = ""
            if row[0] == "auction":
                key = "auktion"
            elif row[0] == "fixed_price":
                key = "fasta bordet"
            stat[key] = row[1]

        # Get total sum and number of sales per auction or fleamarket
        cur.execute("SELECT sum(sold_price), count(sold_price), sold_on FROM posts WHERE sold_price>0 AND sold_on IS NOT 'unsold' GROUP BY sold_on")
        res2 = cur.fetchall()
        tot_sold_sum = 0

        tot_nr_sold_posts = 0
        tot_data_type = [[u"Sålt på", u"Antal inlämnade poster", u"Antal sålda poster", u"Summa"]]

        for row in res2:
            tot_sold_sum += row[0]
            tot_nr_sold_posts += row[1]
            tot_data_type.append([row[2], stat[row[2]], row[1], int(row[0])])

        tot_sold_sum = int(tot_sold_sum)
        tot_commision = calculate_commission(tot_sold_sum, commision)
        tot_extra_label_fees = sum(row[9] for row in data)
        netto = int(max(0, tot_sold_sum - tot_commision - tot_extra_label_fees))

        tot_data = [
            tot_sold_sum,
            tot_commision,
            netto,
            tot_nr_posts,
            tot_nr_sold_posts,
            tot_data_type,
            tot_extra_label_fees,
        ]

    pdf = economic_pdf.make_pdf(data, tot_data)
    return pdf



def clerk_receipt_view(selected_id=None):
    """
    Generates a downloadable pdf of seller receipts
    :param selected_id: selected seller id or None for all sellers
    :return: pdf response
    """
    pdf = get_clerk_receipt_pdf()

    response = make_response(pdf)
    response.headers['Content-Disposition'] = "attachment; filename=clerk_receipt.pdf"
    response.mimetype = 'application/pdf'
    return response



def clerk_receipt_server_print(selected_id=None):
    """
    Writes the compilation pdf on a printer connected to the server via CUPS
    :param selected_id: selected seller id or None for all sellers
    :return: Nothing
    """
    pdf = get_clerk_receipt_pdf()
    server_printing.server_print(pdf, printer="paper")
    return '', 204  # empty response



def get_clerk_receipt_pdf():
    """
    Creates a pdf with all the auction objects for printing
    :return: a pdf
    """
    clerk_id = current_user.get_id()
    with database_connection() as conn:
        club_name, club_short_name, event_name, event_date, event_city, commision = get_auction_info()
        cur = conn.cursor()
        sql = """SELECT sellers.name, SUM(sold_price) FROM posts
                 JOIN sellers ON sellers.seller_id = posts.sold_by
                 WHERE posts.sold_by = ? AND posts.sold_on IS NOT 'unsold'"""
        cur.execute(sql, [clerk_id])
        data = cur.fetchone()
        m_c_r_p = make_clerk_receipt_pdf.make_clerk_receipt_pdf(event_name, club_name, club_short_name,  event_date, event_city)
        pdf = m_c_r_p.make_pdf(data)
        return pdf



def wall_list_view():
    """
    Generates a pdf with all aucktion posts, renders as pdf
    :return: pdf
    """
    pdf = get_auction_wall_list()

    response = make_response(pdf)
    response.headers['Content-Disposition'] = "attachment; filename=wall_list.pdf"
    response.mimetype = 'application/pdf'
    return response



def wall_list_server_print():
    """
    Writes the wall list pdf on a printer connected to the server via CUPS
    :return: Nothing
    """
    pdf = get_auction_wall_list()
    server_printing.server_print(pdf, printer="paper")
    return '', 204  # empty response



def get_auction_wall_list():
    """
    Creates a pdf with all the auction objects for printing
    :return: a pdf
    """

    with database_connection() as conn:
        club_name, club_short_name, event_name, event_date, event_city, commision = get_auction_info()

        cur = conn.cursor()
        sql = """Select posts.obj_id, posts.scientific_name, posts.plain_name, posts.minimum_price from posts
                 join used_types on used_types.type_id=posts.type
                 where used_types.sale_type='auction' """
        cur.execute(sql)
        my_headings = [("Post", "Vetenskapligt namn", "Populärnamn", "Min pris")]
        my_data = cur.fetchall()
        cur.execute(sql)
        my_headings.extend(my_data)  # Add headings to list of auction objects

        m_w_l = make_wall_list_pdf.MakeWallList(club_name, event_name, event_date, event_city)
        pdf = m_w_l.make_pdf(my_headings)
        return pdf



def compilation_view(selected_id=None):
    """
    Generates a downloadable pdf of seller receipts
    :param selected_id: selected seller id or None for all sellers
    :return: pdf response
    """
    pdf = get_compilation_pdf(selected_id=selected_id)

    response = make_response(pdf)
    response.headers['Content-Disposition'] = "attachment; filename=result.pdf"
    response.mimetype = 'application/pdf'
    return response



def compilation_view_checked():
    """
    Generates a downloadable pdf of seller receipts for sellers that have checked in at the event
    :return: pdf response
    """
    pdf = get_compilation_pdf(only_checked=True)

    response = make_response(pdf)
    response.headers['Content-Disposition'] = "attachment; filename=result.pdf"
    response.mimetype = 'application/pdf'
    return response



def compilation_server_print(selected_id=None):
    """
    Writes the compilation pdf on a printer connected to the server via CUPS
    :param selected_id: selected seller id or None for all sellers
    :return: Nothing
    """
    pdf = get_compilation_pdf(selected_id=selected_id)
    server_printing.server_print(pdf, printer="paper")
    return '', 204  # empty response



def compilation_server_print_checked():
    """
    Writes the compilation pdf on a printer connected to the server via CUPS for sellers that have checked in at the event
    :return: Nothing
    """
    pdf = get_compilation_pdf(only_checked=True)
    server_printing.server_print(pdf, printer="paper")
    return '', 204  # empty response



def get_compilation_pdf(selected_id=None, only_checked=False, include_receipt=True):
    """
    Generates a pdf with a compilation of the sales for each seller or for a singels seller identified by the seller id.
    :param selected_id:
    :param only_checked: Only select the sellers that have checked in at the event
    :return: a pdf as a cStringIO object
    """
    data = []
    with database_connection() as conn:
        cur = conn.cursor()
        club_name, club_short_name, event_name, event_date, event_city, commision = get_auction_info()
        comp_pdf = make_compilation_pdf.Compilation(club_name, event_name, event_date, event_city, commision)

        if selected_id:
            seller_ids = [[selected_id]]
        else:
            if only_checked:
                seller_sql = 'SELECT DISTINCT seller_id FROM sellers WHERE has_checked_in="yes"'
            else:
                seller_sql = 'SELECT DISTINCT seller_id FROM sellers'
            cur.execute(seller_sql)
            seller_ids = cur.fetchall()

        print(seller_ids)
        for seller_id in seller_ids:
            seller_id = seller_id[0]
            cur.execute("SELECT name FROM sellers WHERE seller_id=?", [seller_id])
            names = cur.fetchone()
            seller_name = " ".join(names)
            # Get sold total sum
            cur.execute("SELECT sum(sold_price) FROM posts WHERE seller_id=? AND sold_price>0 AND sold_on IS NOT 'unsold'", [seller_id])
            sold_for = cur.fetchone()[0]

            try:
                tot_sold = int(sold_for)
            except TypeError:
                tot_sold = 0

            extra_label_fees = get_seller_extra_label_fees(conn, seller_id)

            if tot_sold <= 0 and extra_label_fees <= 0 and (selected_id is None) and not only_checked:
                print("Skipping seller {} with no sales or extra-label fees".format(seller_id))
                continue

            # cur.execute("SELECT posts.obj_id, used_types.description, (posts.plain_name || ' ' || posts.scientific_name) as name , posts.sold_price, posts.sold_on FROM posts INNER JOIN used_types on posts.type=used_types.type_id WHERE posts.seller_id = ? and posts.sold_price>0", [seller_id])
            cur.execute("SELECT posts.obj_id, used_types.description, (posts.plain_name || ' ' || posts.scientific_name) as name , posts.sold_price, posts.sold_on, posts.is_checked_in FROM posts INNER JOIN used_types on posts.type=used_types.type_id WHERE posts.seller_id = ?", [seller_id])
            res = cur.fetchall()
            data_posts = [[u'Post', u'Typ', u'Namn', u'Pris', u'Såld på', u'incheckad']]
            for posts in res:
                if posts[3] is None or posts[4] == "unsold":
                    price = ""
                else:
                    price = int(posts[3])
                if posts[4] == "unsold":  # Removes "unsold" in the list
                    sold_at = ""
                else:
                    sold_at = posts[4]
                if posts[5] == "yes":
                    in_checkad = "Ja"
                else:
                    in_checkad = "Nej"
                    
                data_posts.append([posts[0], posts[1], posts[2].strip(), price, sold_at, in_checkad])
            data.append([seller_id, seller_name, sold_for, data_posts, extra_label_fees])
            print(data)
    pdf = comp_pdf.make_pdf(data, include_receipt=include_receipt)
    return pdf



def receipt_view(selected_id=None):
    """
    Generates a downloadable pdf of seller receipts
    :param selected_id: selected seller id or None for all sellers
    :return: pdf response
    """
    pdf = get_receipt_pdf(selected_id)

    response = make_response(pdf)
    response.headers['Content-Disposition'] = "attachment; filename=receipt.pdf"
    response.mimetype = 'application/pdf'
    return response



def receipt_server_print(selected_id=None):
    """
    Writes the receipt pdf on a printer connected to the server via CUPS
    :param selected_id: selected seller id or None for all sellers
    :return: Nothing
    """
    pdf = get_receipt_pdf(selected_id)
    server_printing.server_print(pdf, printer="paper")
    return '', 204  # empty response



def get_receipt_pdf(selected_id=None, checked=False):
    """
    Generates a receipt pdf for one or all sellers.
    :param selected_id: id of selected seller or none for all
    :param checked: Only for the sellers that have checked in at the event
    :return: a pdf as a cStringIO object
    """
    data = []
    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT hosting_association, hosting_association_abrv, city, event_name, year, date from auction_info")
        auction_info = cur.fetchone()
        hosting_association = auction_info[0]
        hosting_association_abrv = auction_info[1]
        city = auction_info[2]
        event_name = auction_info[3]
        # year = auction_info[4]
        auction_date = auction_info[5]

        receipt_pdf = make_receipt_pdf.Receipt(event_name, hosting_association, hosting_association_abrv, auction_date, city)
        seller_ids = []
        if selected_id:
            seller_ids = [[selected_id]]
        else:
            seller_sql = 'SELECT DISTINCT seller_id FROM posts ORDER BY seller_id'
            cur.execute(seller_sql)
            seller_ids = cur.fetchall()

        for seller_id in seller_ids:
            cur.execute("SELECT name, address, email, phone, aquarium_club FROM sellers WHERE seller_id=?", seller_id)
            result = cur.fetchone()
            seller_name = result[0]
            # seller_address = result[1]
            # seller_email = result[2]
            seller_phone = result[3]
            seller_club = result[4]
            cur.execute("SELECT obj_id  FROM posts WHERE seller_id = ? ORDER BY obj_id", seller_id)
            res = cur.fetchall()
            registered_post_ids = []
            for posts in res:
                registered_post_ids.append(posts[0])
            nr_posts = len(registered_post_ids)
            shorter = list_shorter.ListShorter()
            registered_post_ids = shorter.short(registered_post_ids)
            
            cur.execute('SELECT obj_id  FROM posts WHERE seller_id = ? and is_checked_in = "yes" ORDER BY obj_id', seller_id)
            res = cur.fetchall()
            checked_in_post_ids = []
            for posts in res:
                checked_in_post_ids.append(posts[0])
            check_in_nr_posts = len(checked_in_post_ids)
            shorter = list_shorter.ListShorter()
            checked_in_post_ids = shorter.short(checked_in_post_ids)

            extra_label_fees = get_seller_extra_label_fees(conn, seller_id[0])

            data.append([
                seller_id,
                seller_name,
                seller_club,
                seller_phone,
                nr_posts,
                check_in_nr_posts,
                registered_post_ids,
                checked_in_post_ids,
                extra_label_fees,
            ])

    pdf = receipt_pdf.make_pdf(data)
    return pdf

