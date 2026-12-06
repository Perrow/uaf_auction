import pymupdf
import pytest
from reportlab.lib.units import mm

from label_preview import make_label_preview_png
from zlabels import ZLabels


SELLER = [2, "Testsäljare", "000", "Testklubb"]


def spans_on(page):
    return {
        span["text"]: span
        for block in page.get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line["spans"]
    }


@pytest.mark.parametrize("label_type", [
    ZLabels.with_margins_24,
    ZLabels.with_margins_24_typ_2,
    ZLabels.without_margins_24,
    ZLabels.with_top_margin_24,
])
@pytest.mark.parametrize("price", [60, 12999, 123456])
def test_fixed_price_amount_is_larger_and_fits_label_and_preview(label_type, price):
    labels = ZLabels("test", "Testauktion", "2026-12-01", label_type, "no")
    post = [100000, "Testpost", "Testus testus", price, None, "fixed_price", 1, "Kort beskrivning"]
    pdf = labels.make_pdf([[*SELLER, [post]]])

    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        page = document[0]
        spans = spans_on(page)
        amount = spans[str(price)]
        currency = next(span for name, span in spans.items() if name.strip() == "kr")
        assert amount["size"] > 7
        assert amount["bbox"][0] >= labels.paper_left_right_margin + labels.printer_margin
        assert currency["bbox"][2] <= labels.paper_left_right_margin + labels.printer_margin + labels.left_margin
        assert amount["bbox"][1] >= spans["Fastpris"]["bbox"][3]
        assert amount["bbox"][3] <= labels.paper_top_bottom_margin + labels.label_height - labels.printer_margin

        scale = 200 / 72
        clip = pymupdf.Rect(
            labels.paper_left_right_margin, labels.paper_top_bottom_margin,
            labels.paper_left_right_margin + labels.label_width,
            labels.paper_top_bottom_margin + labels.label_height,
        )
        expected_png = page.get_pixmap(
            matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False,
        ).tobytes("png")
        assert make_label_preview_png(labels, SELLER, post) == expected_png


def test_auction_minimum_price_keeps_its_font_and_position():
    labels = ZLabels("test", "Testauktion", "2026-12-01", ZLabels.without_margins_24, "no")
    post = [123, "Testpost", "Testus testus", None, 60, "auction", 1, ""]
    pdf = labels.make_pdf([[*SELLER, [post]]])
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        price = spans_on(document[0])["60 kr"]
        assert price["size"] == 7
        assert price["origin"][1] == pytest.approx(labels.printer_margin + labels.row_height * 6 + 4.8 * mm)
