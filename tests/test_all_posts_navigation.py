def test_all_posts_menu_is_direct_and_matches_role_permissions(client, login, database):
    menu_link = 'href="/list"><i class="fa fa-list" aria-hidden="true"></i> Föranmält gods</a>'

    assert menu_link in client.get("/").get_data(as_text=True)
    assert client.get("/list").status_code == 200
    login()
    assert menu_link in client.get("/").get_data(as_text=True)
    login("admin")
    assert menu_link in client.get("/").get_data(as_text=True)

    _, query = database
    query("UPDATE sellers SET is_cashier = 1 WHERE seller_id = 2")
    login()
    assert menu_link not in client.get("/loppis").get_data(as_text=True)
    assert client.get("/list").status_code == 403
