def test_label_preview_explains_interactive_images(client, login):
    login()
    response = client.get("/list_my_posts")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Klicka på en etikettbild för att se hur etiketten kommer att se ut." in html
    assert html.count('data-bs-target="#labelPreviewModal"') == 4
    assert 'aria-label="Visa alla etiketter för post 101"' in html
