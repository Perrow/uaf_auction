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


@pytest.mark.parametrize("label_type", [
    ZLabels.with_margins_24,
    ZLabels.with_margins_24_typ_2,
    ZLabels.without_margins_24,
    ZLabels.with_top_margin_24,
])
@pytest.mark.parametrize("price", [60, 12999, 123456])
def test_auction_minimum_price_matches_fixed_price(label_type, price):
    labels = ZLabels("test", "Testauktion", "2026-12-01", label_type, "no")
    auction = [100000, "Testpost", "Testus testus", None, price, "auction", 1, ""]
    fixed = [100000, "Testpost", "Testus testus", price, None, "fixed_price", 1, ""]
    with pymupdf.open(stream=labels.make_pdf([[*SELLER, [auction]]]), filetype="pdf") as document:
        spans = spans_on(document[0])
        amount = spans[str(price)]
        currency = next(span for name, span in spans.items() if name.strip() == "kr")
        assert "Minimipris" in spans
        assert currency["size"] == 7
        assert amount["bbox"][0] >= labels.paper_left_right_margin + labels.printer_margin
        assert currency["bbox"][2] <= labels.paper_left_right_margin + labels.printer_margin + labels.left_margin
        assert amount["bbox"][3] <= labels.paper_top_bottom_margin + labels.label_height - labels.printer_margin
        assert amount["origin"][1] > spans["Minimipris"]["origin"][1]
        with pymupdf.open(stream=labels.make_pdf([[*SELLER, [fixed]]]), filetype="pdf") as fixed_document:
            assert amount["size"] == pytest.approx(spans_on(fixed_document[0])[str(price)]["size"])
