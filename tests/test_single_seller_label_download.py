def test_seller_confirms_only_labels_in_download(client, login, database):
    _, query = database
    query("UPDATE posts SET seller_id = 1 WHERE obj_id = 101")
    login()
    assert client.get("/my_labels/1").status_code == 302
    response = client.get("/my_labels/2")
    token = response.headers["X-Label-Download-Token"]
    assert query("SELECT DISTINCT label_printed FROM posts") == [("no",)]
    login("admin")
    assert client.post("/confirm_label_print", data={"download_token": token}).status_code == 409
    login()
    assert client.post("/confirm_label_print", data={"download_token": token}).status_code == 204
    assert client.post("/confirm_label_print", data={"download_token": token}).status_code == 409
    assert query("SELECT label_printed FROM posts ORDER BY obj_id") == [("no",), ("yes",)]
