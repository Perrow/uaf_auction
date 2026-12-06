def test_water_conditions_guidance_precedes_seller_registration_form(client, login, database):
    login()
    response = client.get("/register_many_posts")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    instruction = html.index('id="water_conditions_note"')
    form = html.index('id="register_form"')
    assert instruction < form
    assert "osmosvatten eller bräckt vatten" in html[instruction:form]
    assert "postens beskrivning" in html[instruction:form]

    _, query = database
    query("UPDATE auction_info SET registration_open = 'no'")
    closed_page = client.get("/register_many_posts").get_data(as_text=True)
    assert 'id="water_conditions_note"' not in closed_page
    assert 'id="register_form"' not in closed_page
