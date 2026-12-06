def test_recent_fixed_price_sales_filter_sort_and_allow_cashier(client, login, database):
    _, query = database
    route = "/loppis/senast-salda"
    assert client.get(route).location.startswith("/login")
    login()
    assert client.get(route).location == "/"
    login("admin")
    assert "Inga varor" in client.get(route).get_data(as_text=True)

    query("""
        INSERT INTO posts (obj_id, seller_id, plain_name, description, sold_on, sold_price, time_stamp_sold)
        VALUES (201, 2, 'Äldre loppispost', '', 'fasta bordet', 10, '2026-01-03 12:00:00'),
               (202, 2, '', 'Nyare beskrivning', 'fasta bordet', 20.50, '2026-01-03 12:15:00'),
               (203, 2, 'Auktionsförsäljning', '', 'auktion', 30, '2026-01-03 13:00:00'),
               (204, 2, 'Återtagen försäljning', '', 'unsold', 40, '2026-01-03 14:00:00')
    """)
    assert client.post("/cashier/2", data={"cashier": "1"}).status_code == 302
    assert login().location == "/loppis"

    html = client.get(route).get_data(as_text=True)
    assert html.index("#202") < html.index("#201")
    assert "Nyare beskrivning" in html
    assert "20,50 kr · 2026-01-03 12:15:00" in html
    assert "#203" not in html
    assert "#204" not in html

    cash_page = client.get("/loppis").get_data(as_text=True)
    assert 'id="flea_market_form"' in cash_page
    assert 'data-refresh-url="/loppis/senast-salda"' in cash_page
    assert "Nyare beskrivning" in cash_page
