from pathlib import Path
from subprocess import CompletedProcess

from flask import url_for


SETTINGS_ROUTES = {
    "set_notification_address": "/set_notification_address",
    "send_test_mail": "/send_test_mail",
    "setup_labels": "/setup_labels",
    "setup_printer": "/setup_printer",
    "download_database": "/download_database",
    "get_database": "/get_database/",
}


def test_settings_routes_keep_admin_permissions(app, client, login):
    with app.test_request_context():
        for endpoint, path in SETTINGS_ROUTES.items():
            assert url_for(endpoint) == path

    for path in SETTINGS_ROUTES.values():
        response = client.get(path)
        assert response.status_code == 302
        assert response.location.startswith("/login?")

    assert login().status_code == 302
    for path in SETTINGS_ROUTES.values():
        response = client.get(path)
        assert response.status_code == 302
        assert response.location == "/"


def test_admin_settings_persist_and_download_database(client, login, database, monkeypatch):
    path, query = database
    assert login("admin").status_code == 302

    def fake_lpstat(command, **kwargs):
        assert command == ["lpstat", "-a"]
        return CompletedProcess(command, 0, stdout=b"test-label enabled", stderr=b"")

    monkeypatch.setattr("subprocess.run", fake_lpstat)
    assert b"test-label" in client.get("/setup_printer").data

    settings = (
        (
            "/setup_printer",
            {"label_printer": "test-label", "paper_printer": "test-paper"},
            "SELECT purpose, cups_name FROM printers ORDER BY purpose",
            [("label", "test-label"), ("paper", "test-paper")],
        ),
        (
            "/setup_labels",
            {"label": "without_margins_24", "border": "no"},
            "SELECT label_type, border FROM label_type",
            [("without_margins_24", "no")],
        ),
        (
            "/set_notification_address",
            {"email_address": "notify@example.invalid"},
            "SELECT email FROM notification_email",
            [("notify@example.invalid",)],
        ),
    )
    for route, fields, sql, expected in settings:
        assert client.post(route, data=fields).status_code == 302
        assert query(sql) == expected
        assert client.get(route).status_code == 200

    assert client.get("/download_database").status_code == 200
    response = client.get("/get_database/")
    assert response.status_code == 200
    assert response.headers["Content-Disposition"].startswith("attachment;")
    assert response.data == Path(path).read_bytes()
    response.close()
