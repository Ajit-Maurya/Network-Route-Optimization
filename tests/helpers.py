def assert_error(response, status):
    """Every error uses one shape: exactly {"error": "<non-empty message>"}."""
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert isinstance(body["error"], str) and body["error"]
    return body["error"]
