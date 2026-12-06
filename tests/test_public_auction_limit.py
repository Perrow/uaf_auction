def test_homepage_shows_configured_auction_limit_to_visitors(app, client, login):
    assert "Maxantal auktionsposter" not in client.get("/").get_data(as_text=True)
    login("admin")
    assert client.post("/post_limit", data={"max_registered_posts": "500"}).status_code == 302
    visitor = app.test_client()
    assert "Maxantal auktionsposter: 500" in visitor.get("/").get_data(as_text=True)
    assert client.post("/post_limit", data={"max_registered_posts": ""}).status_code == 302
    assert "Maxantal auktionsposter" not in visitor.get("/").get_data(as_text=True)
