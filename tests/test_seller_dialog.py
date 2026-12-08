import pytest
from flask import url_for


def test_seller_dialog_keeps_contact_details_and_actions(client, login, database, app):
    _, query = database
    query("UPDATE sellers SET address = 'Testvägen 2', is_cashier = 1 WHERE seller_id = 2")
    login("admin")

    assert client.get("/list_seller_info").location == "/list_seller_actions"
    response = client.get("/list_seller_actions")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    table, dialogs = html.split("</table>", 1)
    assert 'data-bs-target="#seller-2"' in table
    assert "Kassa" in table
    assert '<a class="dropdown-item" href="/list_seller_info"' not in table
    dialog = dialogs.split('id="seller-2"', 1)[1]
    assert 'aria-labelledby="seller-title-2"' in dialog
    assert 'data-bs-dismiss="modal"' in dialog
    assert "Testvägen 2" in dialog
    assert "seller@example.invalid" in dialog
    assert "Testklubb" in dialog
    assert "Ta bort kassabehörighet" in dialog
    assert "data-confirm=" in dialog

    with app.test_request_context():
        for endpoint in (
            "labels_view", "unprinted_labels", "labels_server_print",
            "unprinted_labels_server_print", "reset_printed_labels",
            "receipt_view", "receipt_server_print", "compilation_view",
            "compilation_server_print",
        ):
            assert f'href="{url_for(endpoint, selected_id=2)}"' in dialog
        for endpoint in ("list_seller_posts", "edit_password", "delete_seller", "make_admin"):
            assert f'href="{url_for(endpoint, seller_id=2)}"' in dialog
        assert f'action="{url_for("set_cashier_role", seller_id=2)}"' in dialog


@pytest.mark.parametrize("route", ["/list_seller_actions", "/list_seller_info"])
def test_seller_management_pages_still_require_admin(client, login, route):
    assert "/login" in client.get(route).location
    login()
    assert client.get(route).location == "/"
