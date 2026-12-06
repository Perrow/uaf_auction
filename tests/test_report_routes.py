def test_reports_and_receipts_remain_available(client, login, database):
    _, query = database
    query("UPDATE posts SET sold_price = 60, sold_on = 'auktion' WHERE obj_id = 101")
    query("UPDATE posts SET is_checked_in = 'yes' WHERE obj_id = 101")
    login()
    assert client.get("/economic_report_view").location == "/"
    login("admin")
    assert client.get("/reports").status_code == 200
    for route in ("/economic_report_view", "/compilation_view/2", "/compilation_view_checked", "/receipt/2"):
        response = client.get(route)
        assert response.status_code == 200
        assert response.mimetype == "application/pdf"
        assert response.data.startswith(b"%PDF")
