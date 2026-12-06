"""Administration for notifications, printers, labels and database downloads."""

import smtplib
import subprocess
from email.mime.text import MIMEText

from flask import current_app, flash, redirect, render_template, request, send_file, url_for

from database import database_connection, database_path


def register_routes(app, admin_required):
    """Register system settings with the existing admin permissions."""
    for view in (set_notification_address, setup_labels, setup_printer):
        app.add_url_rule(f"/{view.__name__}", view_func=admin_required(view), methods=["GET", "POST"])

    for view in (send_test_mail, download_database):
        app.add_url_rule(f"/{view.__name__}", view_func=admin_required(view))

    app.add_url_rule("/get_database/", view_func=admin_required(get_database))


def get_email_notification_address():
    """
    Fetch the notification email address from the database
    :return: str with the email address
    """

    with database_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT email FROM notification_email")
        email = cur.fetchone()
        if email:
            return email[0]
        else:
            return ""


def send_email(subject, message):
    """
    Sends an email message to the configured notification address.
    SMTP settings are read from config.cfg.
    """
    send_to = get_email_notification_address()
    if send_to == "":
        return

    host = current_app.config.get("SMTP_HOST", "")
    port = int(current_app.config.get("SMTP_PORT", 25))
    use_ssl = bool(current_app.config.get("SMTP_USE_SSL", False))
    use_starttls = bool(current_app.config.get("SMTP_USE_STARTTLS", False))
    username = current_app.config.get("SMTP_USERNAME", "")
    password = current_app.config.get("SMTP_PASSWORD", "")
    sender = current_app.config.get("SMTP_FROM", "") or username

    if not host or not sender:
        print("Failed to send notification email: SMTP configuration is incomplete")
        return
    if use_ssl and use_starttls:
        print("Failed to send notification email: both SSL and STARTTLS are enabled")
        return

    msg = MIMEText(message)
    msg['Subject'] = subject
    msg['From'] = sender
    msg['To'] = send_to

    try:
        if use_ssl:
            server = smtplib.SMTP_SSL(host, port)
        else:
            server = smtplib.SMTP(host, port)

        try:
            server.ehlo()
            if use_starttls:
                server.starttls()
                server.ehlo()
            if username:
                server.login(username, password)
            server.sendmail(sender, send_to, msg.as_bytes())
        finally:
            server.quit()
    except Exception as error:
        print("Failed to send notification email\n{}".format(error))


def set_notification_address():
    if request.method == 'POST':
        email_address = request.form['email_address']
        with database_connection() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM notification_email")
            cur.execute("INSERT INTO notification_email (email) VALUES (?)", [email_address])
            return redirect(url_for('set_notification_address'))
    else:
        with database_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT email FROM notification_email")
            res = cur.fetchone()
            if res:
                cur_address = res[0]
            else:
                cur_address = ""
        return render_template('set_notification_address.html', current_email=cur_address)


def send_test_mail():
    """
    Sends a test email to the notification email address
    :return:
    """
    send_email("Test av notifieringsemail", "Om du får det här mailet så fungerar notifieringsemailen som den ska.")
    print("Sent test mail")
    flash("Email skickat.")
    return redirect(url_for('set_notification_address'))


def setup_labels():
    if request.method == "POST":
        label_type = request.form['label']
        border = request.form['border']
        print("selected label_type", label_type, border)
        with database_connection() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM label_type")
            cur.execute("INSERT INTO label_type (label_type, border) VALUES (?, ? )", [label_type, border])
        flash("Etikettformat ändrat.")
        return redirect(url_for('index'))
    else:
        label_type = ""
        border = "no"
        with database_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT label_type, border FROM label_type")
            data = cur.fetchone()
            if data is not None:
                label_type = data[0]
                border = data[1]
            #print(data)
        return render_template('setup_labels.html', label_type=label_type, border=border)


def setup_printer():
    """
    Setup printers
    :return:
    """
    if request.method == 'POST':
        # ?label_printer=Samsung_ML-331x_Series&paper_printer=HL1110
        label_printer = request.form['label_printer']
        paper_printer = request.form['paper_printer']
        printers = (
            ("label", label_printer),
            ("paper", paper_printer)
        )
        with database_connection() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM printers")
            cur.executemany("INSERT INTO printers (purpose, cups_name) VALUES (?, ?)", printers)

        flash("Etikettskrivare: {}".format(label_printer))
        flash("Pappersskrivare: {}".format(paper_printer))

        return redirect(url_for('setup_printer'))
    else:

        printers_found = False
        try:
            result = subprocess.run(['lpstat', '-a'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            all_printer_str = result.stdout.decode("utf-8")
            err_msg = result.stderr.decode("utf-8")

            all_printers_lst = str(all_printer_str).strip().split("\n")
            printer_names = []
            # Split words in each row and save the printer name
            if err_msg == "":
                for row in all_printers_lst:
                    words = row.split()
                    printer_names.append(words[0].strip())
                    printers_found = True
        except FileNotFoundError:
            print("Skrivar sytem CUPS är inte installerat. Inga skrivare hittades")
            printer_names = []
            printers_found = False
        # print(default_printer)
        print("Found printers: {}".format(printer_names))
        return render_template('setup_printer.html', printers=printer_names, printers_found=printers_found)


def download_database():
    """
    Download database page
    :return:
    """
    return render_template('download_database.html')


def get_database():
    try:
        filename = database_path()
        return send_file(filename, as_attachment=True)
    except Exception as e:
        return str(e)
