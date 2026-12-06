import pymupdf
import pytest

from zlabels import ZLabels


def seller(seller_id, name, physical_labels, *, extra=False):
    posts = [
        [seller_id * 100 + i, "", f"Species{i}", "", "", "auction", 1, ""]
        for i in range(physical_labels - int(extra))
    ]
    if extra:
        posts.append([*posts[-1], "Extra content"])
    return [seller_id, name, "", "", posts]


def rendered_pages(data, *, dividers):
    labels = ZLabels("labels", "Test", "2026-01-01", ZLabels.without_margins_24, "no")
    with pymupdf.open(stream=labels.make_pdf(data, seller_dividers=dividers)) as pdf:
        return [page.get_text() for page in pdf]


@pytest.mark.parametrize(
    ("first_count", "next_count", "has_extra", "information_page", "next_title_visible"),
    [
        (2, 3, False, 0, True),  # existing gap after a partial row
        (3, 3, False, 0, True),  # existing gap after a complete row
        (21, 2, False, 1, True),  # next page with space
        (24, 3, False, 1, False),  # next page with exact rows
        (24, 3, True, 1, False),  # second post also has an extra label
        (24, 2, True, 1, True),  # one post and one extra label
        (24, 25, False, 1, True),  # spans multiple pages
    ],
)
def test_dividers_preserve_label_and_page_counts(
    first_count, next_count, has_extra, information_page, next_title_visible
):
    data = [seller(7, "Anna Test", first_count), seller(8, "Bo Test", next_count, extra=has_extra)]
    baseline = rendered_pages(data, dividers=False)
    pages = rendered_pages(data, dividers=True)

    assert len(pages) == len(baseline)
    assert sum(page.count("Test - 2026-01-01") + page.count("Extra content") for page in pages) == (
        first_count + next_count
    )
    assert ("Säljare 8" in pages[information_page]) is next_title_visible
    if next_title_visible:
        assert pages[information_page].index("Säljare 8") < pages[information_page].index("Species0", pages[information_page].index("Säljare 8"))
    assert ("Säljare 7" in pages[0]) is bool(first_count % 3)
