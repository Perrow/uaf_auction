from itertools import takewhile

import pymupdf
import pytest

from make_receipt_pdf import Receipt


@pytest.mark.parametrize(
    "name",
    ["Åsa & Örjan", "Åsa Andersson Ekström & Örjan Andersson Lindgren Testsäljare"],
)
def test_seller_name_is_first_and_largest_on_each_receipt_page(name):
    receipt = Receipt("Testauktion", "Testföreningen", "TF", "2026-11-28", "Uppsala")
    pdf = receipt.make_pdf([["25", name, "Testklubben", "000", 2, 1, "101–102", "101", 10]])

    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        assert len(document) == 2

        for page in document:
            spans = [
                span for block in page.get_text("dict")["blocks"] if block["type"] == 0
                for line in block["lines"] for span in line["spans"]
            ]
            heading = list(takewhile(lambda span: span["size"] == 26, spans))
            body = spans[len(heading):]
            assert " ".join(span["text"].strip() for span in heading) == name
            assert all(span["color"] == 0 for span in heading)
            assert all(span["bbox"][1] >= heading[-1]["bbox"][3] for span in body)
            assert all(span["size"] < 26 for span in body)
            assert "Inlämningskvitto" in page.get_text()
            assert "Testklubben" in page.get_text()

        assert "Avgift extra etiketter:" in document[0].get_text()
        assert "10 kr" in document[0].get_text()
        assert "Kontonummer:" not in document[0].get_text()
        assert "Kontonummer:" in document[1].get_text()
        assert "Undertecknad accepterar ovanstående." in document[1].get_text()
