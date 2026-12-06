import base64


DRAFT = {
    "post_id": "", "seller_id": "", "type": "2",
    "sciname": "Testus testus", "popname": "Testpost",
    "description": "En något längre förklaring med uppgifter om akvariet. " * 8,
    "min_price": "", "fixed_price": "125",
}


def test_draft_warning_returns_both_labels_and_price_only_for_overflow(client, login, database):
    _, query = database
    query("UPDATE auction_info SET extra_label_fee = 12.50")
    login()
    assert client.post("/label_preview/draft", json=dict(DRAFT, description="Kort")).json == {"overflow": False}
    selected = client.post("/label_preview/draft", json=dict(DRAFT, extra_selected=True))
    assert selected.json == {"overflow": False}

    response = client.post("/label_preview/draft", json=DRAFT)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    result = response.json
    assert result["overflow"] and result["provisional_number"]
    assert result["fee"] == 12.50
    assert base64.b64decode(result["ordinary"]).startswith(b"\x89PNG")
    assert base64.b64decode(result["extra"]).startswith(b"\x89PNG")
    assert result["ordinary"] != result["extra"]
    assert query("SELECT COUNT(*) FROM posts") == [(2,)]
    assert query("SELECT COUNT(*) FROM extra_labels") == [(0,)]


def test_previews_use_the_same_rendering_as_labels_after_saving(client, login, database):
    login()
    preview = client.post("/label_preview/draft", json=dict(DRAFT, post_id="102")).json
    assert preview["overflow"] and not preview["provisional_number"]
    data = {key: value for key, value in DRAFT.items() if key not in {"seller_id", "type"}}
    data.update(post_id="102", master_type="2", extra_label="yes")
    assert client.post("/edit_post/102", data=data).status_code == 302
    assert base64.b64decode(preview["ordinary"]) == client.get("/label_preview/102.png").data
    assert base64.b64decode(preview["extra"]) == client.get("/label_preview/102/extra.png").data


def test_preview_for_another_seller_requires_admin(client, login, database):
    login()
    assert client.post("/label_preview/draft", json=dict(DRAFT, seller_id="1")).status_code == 403
    login("admin")
    assert client.post("/label_preview/draft", json=dict(DRAFT, seller_id="2")).json["overflow"]


def test_warning_controls_are_present_on_each_form(client, login):
    login()
    for path in ("/register_many_posts", "/edit_post/102"):
        markup = client.get(path).get_data(as_text=True)
        assert "/label_preview/draft" in markup
        assert 'id="label-overflow-ordinary"' in markup
        assert 'id="label-overflow-extra"' in markup
        assert 'data-label-choice="with"' in markup
        assert 'data-label-choice="without"' in markup
    login("admin")
    assert "/label_preview/draft" in client.get("/admin_register_many_posts").get_data(as_text=True)
