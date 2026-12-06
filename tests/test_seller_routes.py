from flask import url_for


SELLER_LISTS = (
    "list_seller_actions",
    "list_seller_checkin",
    "list_seller_info",
)
SELLER_ACTIONS = (
    "delete_seller",
    "check_in_seller",
    "check_out_seller",
    "close_seller",
    "unclose_seller",
    "make_admin",
    "demote_admin",
)


def test_seller_route_names_and_aliases(app):
    with app.test_request_context():
        for endpoint in (*SELLER_LISTS, *SELLER_ACTIONS):
            assert url_for(endpoint) == f"/{endpoint}"
        for endpoint in SELLER_ACTIONS:
            assert url_for(endpoint, seller_id=2) == f"/{endpoint}/2"


def test_seller_administration_requires_admin(client, login, database):
    _, query = database
    protected_urls = [f"/{endpoint}" for endpoint in SELLER_LISTS]
    protected_urls.extend(f"/{endpoint}/2" for endpoint in SELLER_ACTIONS)

    for path in protected_urls:
        response = client.get(path)
        assert response.status_code == 302
        assert response.location.startswith("/login?")

    assert login().status_code == 302
    for path in protected_urls:
        response = client.get(path)
        assert response.status_code == 302
        assert response.location == "/"

    assert query("SELECT isAdmin, has_checked_in, is_closed FROM sellers WHERE seller_id = 2") == [
        ("no", "no", "no")
    ]
    assert query("SELECT COUNT(*) FROM posts WHERE seller_id = 2") == [(2,)]


def test_seller_lists_and_closing(client, login, database):
    _, query = database
    assert login("admin").status_code == 302
    for endpoint in SELLER_LISTS:
        response = client.get(f"/{endpoint}")
        assert response.status_code == 200
        assert "Testsäljare" in response.get_data(as_text=True)

    for endpoint, closed in (("close_seller", "yes"), ("unclose_seller", "no")):
        response = client.get(f"/{endpoint}/2", headers={"Referer": "/list_seller_checkin"})
        assert response.status_code == 302
        assert response.location == "/list_seller_checkin"
        assert query("SELECT is_closed FROM sellers WHERE seller_id = 2") == [(closed,)]
        assert query("SELECT is_closed FROM posts WHERE seller_id = 2 ORDER BY obj_id") == [
            (closed,), (closed,)
        ]
