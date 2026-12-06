def test_label_preview_explains_interactive_images(client, login):
    login()
    response = client.get("/list_my_posts")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Klicka på en etikettbild för att se hur etiketten kommer att se ut." in html
    assert html.count('data-bs-target="#labelPreviewModal"') == 4
    assert 'aria-label="Visa alla etiketter för post 101"' in html


def test_posts_with_extra_labels_have_a_visible_label_count_on_both_layouts(client, login, database):
    _, query = database
    query("INSERT INTO extra_labels (post_id, text, fee) VALUES (102, 'Test', 10)")
    login()
    html = client.get("/list_my_posts").get_data(as_text=True)
    assert html.count(">2 etiketter<") == 2
    assert html.count('aria-label="Visa två etiketter för post 102"') == 2
    assert html.count('data-extra-preview-url="/label_preview/102/extra.png"') == 2
