def test_only_admin_can_edit_printed_posts_and_print_status_survives(client, login, database):
    _, query = database
    query("UPDATE posts SET label_printed = 'yes' WHERE obj_id = 102")
    form = {
        "post_id": "102", "master_type": "2", "sciname": "Testus testus",
        "popname": "Uppdaterad", "min_price": "", "fixed_price": "55", "description": "Test",
    }
    login()
    assert b'data-edit-url="/edit_post/102"' not in client.get("/list_my_posts").data
    assert client.get("/edit_post/102").location == "/list_my_posts"
    assert client.post("/edit_post/102", data=form).location == "/list_my_posts"
    assert query("SELECT plain_name, label_printed FROM posts WHERE obj_id = 102") == [
        ("Fastprispost", "yes")
    ]
    login("admin")
    assert client.get("/edit_post/102").status_code == 200
    assert client.post("/edit_post/102", data=form).status_code == 302
    assert query("SELECT plain_name, label_printed FROM posts WHERE obj_id = 102") == [
        ("Uppdaterad", "yes")
    ]
