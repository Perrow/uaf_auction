import pytest


@pytest.mark.parametrize(
    ("sale_type", "sort", "expected"),
    [
        ("auction", "name_asc", ["Alfapost", "Zetapost", "Saknar namn"]),
        ("auction", "name_desc", ["Zetapost", "Alfapost", "Saknar namn"]),
        ("fixed_price", "number", ["Fastprispost"]),
        ("all", "number", ["Zetapost", "Fastprispost", "Alfapost", "Saknar namn"]),
    ],
)
def test_all_posts_filters_and_sorts(sale_type, sort, expected, client, login, database):
    _, query = database
    query("UPDATE posts SET scientific_name = ' Zeta testus ', plain_name = 'Zetapost' WHERE obj_id = 101")
    query("""INSERT INTO posts (obj_id, seller_id, scientific_name, plain_name, type)
             VALUES (103, 2, 'alfa testus', 'Alfapost', 1), (104, 2, NULL, 'Saknar namn', 1)""")
    login("admin")

    response = client.get("/list", query_string={"sale_type": sale_type, "sort": sort})
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    table = html.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    assert [name for name in sorted(
        ["Zetapost", "Fastprispost", "Alfapost", "Saknar namn"],
        key=lambda name: table.find(f"<td>{name}</td>"),
    ) if f"<td>{name}</td>" in table] == expected
    assert f'value="{sale_type}" selected' in html
    assert f'value="{sort}" selected' in html
    if sale_type == "auction":
        assert "https://www.google.com/images?q=Saknar namn" in table
        assert 'href="/edit_post/104"' in table
        assert 'href="/delete_post/104"' in table


def test_all_posts_empty_filter_and_invalid_values(client, database):
    _, query = database
    query("DELETE FROM posts WHERE obj_id = 102")

    html = client.get("/list?sale_type=fixed_price").get_data(as_text=True)
    assert "Inga poster matchar filtret." in html
    assert "<table" not in html

    unexpected = client.get("/list?sale_type=unexpected&sort=unexpected").get_data(as_text=True)
    assert 'value="all" selected' in unexpected
    assert 'value="number" selected' in unexpected
    assert "Auktionspost" in unexpected


@pytest.mark.parametrize("sale_type", ["all", "auction", "fixed_price"])
def test_all_posts_shows_configured_limit_independent_of_filter(client, database, sale_type):
    _, query = database
    query("UPDATE used_types SET is_auction = 1 WHERE type_id = 1")
    query("UPDATE auction_info SET max_registered_posts = 500")
    html = client.get("/list", query_string={"sale_type": sale_type}).get_data(as_text=True)
    assert "Auktion: 1 av maximalt 500 poster · Fastpris: 1 poster" in html
    query("UPDATE posts SET deleted_at = '2026-12-06' WHERE obj_id = 101")
    html = client.get("/list").get_data(as_text=True)
    assert "Auktion: 1 av maximalt 500 poster · Fastpris: 1 poster" in html
    query("UPDATE auction_info SET max_registered_posts = NULL")
    html = client.get("/list").get_data(as_text=True)
    assert "Auktion: 0 poster · Fastpris: 1 poster" in html


@pytest.mark.parametrize("sale_type", ["all", "auction", "fixed_price"])
def test_all_posts_shows_registration_deadline(client, database, sale_type):
    _, query = database
    query("UPDATE auction_info SET registration_deadline_utc = NULL")
    html = client.get("/list", query_string={"sale_type": sale_type}).get_data(as_text=True)
    assert "Föranmälan stänger" not in html

    query("UPDATE auction_info SET registration_deadline_utc = '2026-12-18T07:00:00+00:00'")
    response = client.get("/list", query_string={"sale_type": sale_type})
    assert response.status_code == 200
    assert "· Föranmälan stänger 2026-12-18 08:00</div>" in response.get_data(as_text=True)
