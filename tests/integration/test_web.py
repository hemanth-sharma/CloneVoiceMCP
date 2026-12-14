"""The web page is served by the API itself."""


def test_index_page_is_served(client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "VoiceMCP" in response.text
    assert "app.js" in response.text


def test_static_assets_resolve(client) -> None:
    for asset in ("/styles.css", "/api.js", "/app.js", "/recorder.js", "/visualizer.js"):
        response = client.get(asset)
        assert response.status_code == 200, asset


def test_api_routes_still_win_over_static_mount(client) -> None:
    # the static mount is at "/", routes must take precedence
    assert client.get("/v1/profiles/active").status_code == 404
    assert client.get("/openapi.json").status_code == 200
