import re

from test_migrations import EVENT_FORM
from test_post_numbers import post_form


def submit(client, path, **fields):
    response = client.get(path)
    assert response.status_code == 200
    tokens = dict(re.findall(rb'name="((?:csrf|event)_token)" value="([^"]+)"', response.data))
    fields.update({key.decode(): value.decode() for key, value in tokens.items()})
    return client.post(path, data=fields)


def test_species_matching_and_public_display(client, login, database):
    _, query = database
    login("admin")
    assert b'Artdatabas' in client.get('/auktion').data
    assert b'Artkoppling' in client.get('/list').data
    for route in ("/display_one", "/display_two", "/display_two_next"):
        assert b"species_info.js" in client.get(route).data
    assert "species" not in client.get("/json/101").json

    assert submit(client, "/arter/ny", scientific_name="Exemplus exemplus",
                  aliases="Testus testus\nTestus sp.\nTestus cf. exemplus",
                  adult_size_cm="5,5", announcer_notes="Intern kommentar").status_code == 302
    assert b'Exemplus exemplus' in client.get('/arter?q=Testus').data
    query("UPDATE posts SET scientific_name = '  TESTUS   testus ' WHERE obj_id = 101")
    post = client.get("/json/101").json
    assert post["species"] == {"adult_size_cm": 5.5}
    assert post["description"] == "Testbeskrivning"
    internal = client.get("/json/101/announcer")
    assert internal.json["species"]["announcer_notes"] == "Intern kommentar"
    assert internal.cache_control.no_store
    assert "species" not in client.get("/json/102").json

    for ambiguous_name in ("Testus", "Testus sp.", "Testus cf. exemplus"):
        query("UPDATE posts SET scientific_name = ? WHERE obj_id = 101", (ambiguous_name,))
        assert "species" not in client.get("/json/101").json
    query("UPDATE posts SET scientific_name = 'Testus testus' WHERE obj_id = 101")
    assert submit(client, "/arter/ny", scientific_name="Andrus andrus",
                  aliases="Testus testus", minimum_tank_l="60").status_code == 302
    assert "species" not in client.get("/json/101").json

    assert submit(client, "/poster/101/art", species_id="2").status_code == 302
    assert client.get("/json/101").json["species"] == {"minimum_tank_l": 60}
    assert submit(client, "/poster/101/art", species_id="none").status_code == 302
    assert "species" not in client.get("/json/101").json
    assert submit(client, "/poster/101/art", species_id="auto").status_code == 302
    assert "species" not in client.get("/json/101").json

    client.get("/logout")
    assert client.get("/json/101/announcer").status_code == 302
    login("seller")
    assert client.get("/arter").status_code == 302
    assert client.get("/json/101/announcer").status_code == 302
    assert client.post("/poster/101/art", data={"species_id": "1"}).status_code == 302
    query("UPDATE sellers SET is_cashier = 1 WHERE seller_id = 2")
    assert client.get("/json/101/announcer").status_code == 200
    assert client.get("/arter").status_code == 403


def test_catalog_edit_validation_and_event_reset(client, login, database):
    _, query = database
    login("admin")
    assert client.post("/arter/ny", data={"scientific_name": "Testus testus"}).status_code == 400
    assert submit(client, "/arter/ny", scientific_name="Testus testus",
                  temperature_min_c="28", temperature_max_c="20").status_code == 400
    assert submit(client, "/arter/ny", scientific_name="Testus testus",
                  temperature_min_c="0").status_code == 302
    assert client.get("/json/101").json["species"] == {"temperature_min_c": 0}
    assert submit(client, "/arter/1", scientific_name="Testus testus",
                  temperature_max_c="24", sources="Föreningens anteckningar").status_code == 302

    assert submit(client, "/poster/101/art", species_id="none").status_code == 302
    assert "species" not in client.get("/json/101").json
    assert client.post("/create_event", data={
        **EVENT_FORM,
        "admin_name": "Ny admin",
        "admin_address": "Testvägen 1",
        "admin_email": "next-admin@example.invalid",
        "admin_phone": "",
        "admin_aquarium_club": "TK",
        "admin_password": "test-password",
    }).status_code == 200
    assert client.post("/admin_register_many_posts", data={
        **post_form(1, "Ny auktionspost"),
        "seller_select": "1",
    }).status_code == 200
    assert query("SELECT obj_id, species_override_id FROM posts") == [(1, None)]
    assert client.get("/json/1").json["species"] == {
        "temperature_max_c": 24, "sources": "Föreningens anteckningar"
    }
