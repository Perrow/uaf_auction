from flask import url_for


ADMIN_ROUTES = {
    "display_one": "/display_one",
    "display_two": "/display_two",
    "display_two_next": "/display_two_next",
    "auction": "/auktion",
    "flea_market": "/loppis",
}


def test_sales_routes_keep_endpoint_names(app):
    with app.test_request_context():
        for endpoint, path in ADMIN_ROUTES.items():
            assert url_for(endpoint) == path
        assert url_for("get_json", post_id=101) == "/json/101"
        assert url_for("json_get_type", type_nr=1) == "/json_get_type/1"
        assert url_for("json_get_sell_types") == "/json_get_sell_types"
        assert url_for("json_sold") == "/json_sold"


def test_display_and_sale_pages_require_admin(client, login):
    for path in ADMIN_ROUTES.values():
        response = client.get(path)
        assert response.status_code == 302
        assert response.location.startswith("/login?")

    assert login().status_code == 302
    for path in ADMIN_ROUTES.values():
        response = client.get(path)
        assert response.status_code == 302
        assert response.location == "/"


def test_sales_json_endpoints_preserve_public_lookup(client):
    post = client.get("/json/102").get_json()
    assert post["obj_id"] == 102
    assert post["type"] == "fixed_price"
    assert post["fixed_price"] == 60
    assert client.get("/json/999").get_json() == {"error": "id not found"}
    assert client.get("/json_get_type/1").get_json()["sale_type"] == "auction"
    assert {item["sale_type"] for item in client.get("/json_get_sell_types").get_json()} == {
        "auction", "fixed_price"
    }
    assert client.get("/json_sold").get_json() == {
        "total": 2,
        "total_auction": 1,
        "sold_auction": 0,
        "sold_auction_percent": 0.0,
        "total_fleamarket": 1,
        "sold_fleamarket": 0,
        "sold_fleamarket_percent": 0.0,
    }
