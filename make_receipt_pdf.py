# coding=utf-8
from reportlab.platypus import PageBreak
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
# from reportlab.lib.colors import red, blueviolet, yellowgreen, lawngreen, black
from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER, TA_JUSTIFY
from reportlab.lib.styles import ParagraphStyle
import os
from xml.sax.saxutils import escape

from PdfLine import LeftLine, CenterLine


class Receipt(object):

    def __init__(self, event_name, association, association_short_name, event_date, event_city):
        """
        Class for generating labels in the size 70*37 mm in a 3 by 8 grid on A4 paper
        :param event_name: Name of the event
        :param association: Name of hosting association
        :param association_short_name: Short form of the hosting associations name
        :param event_date: Date for the event
        :param event_city: location of the event
        """
        self.event_name = event_name
        self.Association = association
        self.Association_short_name = association_short_name
        self.event_date = event_date
        self.event_city = event_city

        self.paper_width, self.paper_height = A4

    def make_pdf(self, data):
        """
        Generate pdf with the data in the data argument
        :param data: data to render in the pdf
        :return: a pdf document
        """
        # import cStringIO
        # output = cStringIO.StringIO()
        from io import BytesIO
        output = BytesIO()
        doc = SimpleDocTemplate(output)

        # Set up styles
        styles = getSampleStyleSheet()
        normal = styles["Normal"]
        # h1 = styles["h1"]
        # h2 = styles["h2"]
        # h3 = styles["h3"]
        title = styles["title"]
        seller_heading = ParagraphStyle(
            name="SellerHeading",
            parent=title,
            fontName="Helvetica-Bold",
            fontSize=26,
            leading=30,
            spaceAfter=5 * mm,
        )

        # Make a right aligned paragraph style
        styles.add(ParagraphStyle(name='RightAlign', alignment=TA_RIGHT))
        normal_right = styles['RightAlign']
        # Make a centered paragraph style
        styles.add(ParagraphStyle(name='Center', alignment=TA_CENTER))
        normal_center = styles['Center']

        basedir = os.path.abspath(os.path.dirname(__file__))
        logo = os.path.join(basedir, "static/img/logo_for_pdf.jpg")
        im = Image(logo, 30 * mm, 30 * mm)
        im.hAlign = "LEFT"
        # Start document
        story = []

        for seller in data:
            seller_id = seller[0]
            seller_name = escape(seller[1] or "")
            seller_association = seller[2]
            seller_phone = seller[3]
            registered_nr_posts = seller[4]
            checked_in_nr_posts = seller[5]
            registered_posts = seller[6]
            checked_in_posts = seller[7]
            extra_label_fee = float(seller[8] if len(seller) > 8 else 0)
            fee_value = int(extra_label_fee) if extra_label_fee.is_integer() else extra_label_fee
            data2 = [[u'Inlämningsnummer:', str(seller_id[0])],
                     [u'Förening:', seller_association],
                     [u'Telefon:', seller_phone],
                     [u'Antal registrerade poster:', str(registered_nr_posts)],
                     [u'Antal inlämnade poster:', str(checked_in_nr_posts)],
                     [u'Registrerade poster:', str(registered_posts)],
                     [u'Inlämnade poster:', str(checked_in_posts)]
                     ]
            seller_data = data2 + [[u'Avgift extra etiketter:', u'{} kr'.format(fee_value)]]

            # Start page 1 sellers receipt

            story.append(Paragraph(seller_name, seller_heading))
            story.append(im)
            p = Paragraph(u"Inlämningskvitto", title)
            story.append(p)
            p = Paragraph(self.event_name, title)
            story.append(p)
            p = Paragraph(self.event_date, title)
            story.append(p)
            line = LeftLine(doc.width)
            story.append(line)
            story.append(Spacer(1, 10 * mm))

            t2 = Table(seller_data)  #, colWidths=(20 * mm, 20 * mm, 100 * mm, 20 * mm, 20 * mm))  # column width
            t2.setStyle(TableStyle([('ALIGN', (0, 0), (0, -1), "RIGHT")]))
            story.append(t2)
            story.append(Spacer(1, 10 * mm))

            p = Paragraph(u"Spara detta inlämningskvitto. Du måste kunna visa upp det för att få ut dina pengar efter auktionens slut.", normal)
            story.append(p)

            story.append(PageBreak())

            # Start page 2 association receipt
            story.append(Paragraph(seller_name, seller_heading))
            story.append(im)
            p = Paragraph(u"{}:s kopia".format(self.Association_short_name), normal_right)
            story.append(p)
            story.append(Spacer(1, 5 * mm))
            p = Paragraph(u"Inlämningskvitto", title)
            story.append(p)
            p = Paragraph(self.event_name, title)
            story.append(p)
            p = Paragraph(self.event_date, title)
            story.append(p)
            line = LeftLine(doc.width)
            story.append(line)
            story.append(Spacer(1, 5 * mm))

            t2 = Table(data2)  #, colWidths=(20 * mm, 20 * mm, 100 * mm, 20 * mm, 20 * mm))  # column width
            t2.setStyle(TableStyle([('ALIGN', (0, 0), (0, 5), "RIGHT")]))
            story.append(t2)
            story.append(Spacer(1, 5 * mm))

            account_number = Table([[u'Kontonummer:', u'____________________________']])
            account_number.setStyle(TableStyle([('ALIGN', (0, 0), (0, -1), "RIGHT")]))
            story.append(account_number)
            story.append(Spacer(1, 5 * mm))

            p = Paragraph(u"Med min underskrift nedan erkänner jag som säljare fullt ansvar för att inlämnade djur och växter är de jag har angett och att de är i god kondition. Jag är ansvarig för att  tillbehör är i det skick som anges och jag har angett de brister som inte omedelbart framgår.", normal)
            story.append(p)
            story.append(Spacer(1, 5 * mm))
            p = Paragraph(u"Om köparen upptäcker att oärlighet i ovanstående har skett riktas ersättningskrav mot säljaren och inte mot förmedlaren {}. {} är efter förmåga behjälpliga vid oenighet.".format(self.Association, self.Association), normal)
            story.append(p)

            story.append(Spacer(1, 5 * mm))
            p = Paragraph(u"Undertecknad accepterar ovanstående.", normal)
            story.append(p)
            story.append(Spacer(1, 5 * mm))
            p = Paragraph(u"{} {}".format(self.event_city, self.event_date), normal_center)
            story.append(p)
            story.append(Spacer(1, 14 * mm))
            line = CenterLine(200, doc.width / 2)
            story.append(line)
            p = Paragraph(u"{}".format(seller_name), normal_center)
            story.append(p)

            story.append(PageBreak())

        doc.build(story)  #, onFirstPage=self.my_first_page) #, onLaterPages=my_later_pages)

        pdf_out = output.getvalue()
        output.close()
        return pdf_out
