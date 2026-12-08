import pytest

from registration_deadline import parse_local_deadline


POST = {
    "type": "2", "sciname": "Testus deadline", "popname": "Ny post",
    "min_price": "", "fixed_price": "55", "description": "Test",
}


@pytest.mark.parametrize(
    ("local_time", "utc_time"),
    [("2026-07-01T18:00", "2026-07-01T16:00:00+00:00"),
     ("2026-12-01T18:00", "2026-12-01T17:00:00+00:00")],
)
def test_deadline_uses_swedish_local_time(local_time, utc_time):
    assert parse_local_deadline(local_time) == utc_time


@pytest.mark.parametrize("local_time", ["2026-03-29T02:30", "2026-10-25T02:30", "not a date"])
def test_deadline_rejects_nonexistent_ambiguous_and_invalid_times(local_time):
    with pytest.raises(ValueError):
        parse_local_deadline(local_time)


def test_seller_deadline_blocks_new_posts_but_keeps_edit_and_can_be_removed(client, login, database):
    _, query = database
    setting_url = "/open_close_registration"

    def set_deadline(value):
        return client.post(setting_url, data={"save_deadline": "1", "registration_deadline": value})

    login()
    assert set_deadline("2000-01-01T10:00").location == "/"
    login("admin")
    assert set_deadline("2099-12-01T18:00").location == setting_url
    assert b'value="2099-12-01T18:00"' in client.get(setting_url).data
    login()
    assert b'id="register_form"' in client.get("/register_many_posts").data
    assert client.post("/register_many_posts", data=POST).location == "/list_my_posts"
    assert query("SELECT COUNT(*) FROM posts") == [(3,)]

    login("admin")
    assert set_deadline("2000-01-01T10:00").location == setting_url
    assert query("SELECT registration_deadline_utc FROM auction_info") == [("2000-01-01T09:00:00+00:00",)]
    login()
    closed = client.post("/register_many_posts", data=POST, follow_redirects=True)
    assert b'id="register_form"' not in closed.data
    assert "2000-01-01 kl. 10:00" in closed.get_data(as_text=True)
    assert query("SELECT COUNT(*) FROM posts") == [(3,)]

    edited = dict(POST, master_type="2", post_id="102")
    assert client.post("/edit_post/102", data=edited).status_code == 302
    assert query("SELECT fixed_price FROM posts WHERE obj_id = 102") == [(55,)]

    login("admin")
    assert set_deadline("").location == setting_url
    assert query("SELECT registration_deadline_utc FROM auction_info") == [(None,)]
    login()
    assert client.post("/register_many_posts", data=POST).location == "/list_my_posts"
    assert query("SELECT COUNT(*) FROM posts") == [(4,)]


def test_deadline_and_auction_limit_both_apply(client, login, database):
    _, query = database
    query("UPDATE auction_info SET max_registered_posts = 1, registration_deadline_utc = '2099-12-01T17:00:00+00:00'")
    query("UPDATE used_types SET is_auction = 1 WHERE type_id = 1")
    login()
    assert client.post("/register_many_posts", data=dict(POST, type="1")).status_code == 302
    assert query("SELECT COUNT(*) FROM posts") == [(2,)]
    assert client.post("/register_many_posts", data=POST).location == "/list_my_posts"
    assert query("SELECT COUNT(*) FROM posts") == [(3,)]
