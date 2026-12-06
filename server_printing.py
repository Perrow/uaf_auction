"""Send a PDF to the configured server printer."""

import os

from database import database_connection


def server_print(pdf, printer="paper"):
    """
    Prints a pdf to the label printer
    :param pdf: pdf data to print
    :param printer: The printer to print on, can be paper of label
    :return:
    """
    # temporary save the pdf
    pdf_temp = "temp_pdf.pdf"
    f = open(pdf_temp, "wb")
    f.write(pdf)
    f.close()
    # get printer
    with database_connection() as conn:
        sql = 'SELECT cups_name FROM printers WHERE purpose=? '
        cur = conn.cursor()
        cur.execute(sql, [printer])
        cups_printer = cur.fetchone()[0]
        if cups_printer == "":  # No printer set
            os.system('lp {}'.format(pdf_temp))
        else:  # Name found
            os.system('lp -d {} {}'.format(cups_printer, pdf_temp))
    os.unlink(pdf_temp)

