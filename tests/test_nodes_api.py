import pytest

from routing.models import Node
from tests.helpers import assert_error

pytestmark = pytest.mark.django_db


def post_node(client, payload):
    return client.post("/nodes", payload, format="json")


def test_create_node_returns_201(api_client):
    response = post_node(api_client, {"name": "ServerA"})

    assert response.status_code == 201
    node = Node.objects.get(name="ServerA")
    assert response.json() == {"id": node.id, "name": "ServerA"}


def test_create_node_missing_name_400(api_client):
    message = assert_error(post_node(api_client, {}), 400)

    assert "name" in message.lower()
    assert Node.objects.count() == 0


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_create_node_empty_name_400(api_client, name):
    assert_error(post_node(api_client, {"name": name}), 400)

    assert Node.objects.count() == 0


def test_create_node_duplicate_400(api_client):
    post_node(api_client, {"name": "ServerA"})

    message = assert_error(post_node(api_client, {"name": "ServerA"}), 400)

    assert "already exists" in message
    assert Node.objects.count() == 1


@pytest.mark.parametrize("name", [123, 1.5, True, None, ["A"], {"x": 1}])
def test_create_node_name_not_string_400(api_client, name):
    assert_error(post_node(api_client, {"name": name}), 400)

    assert Node.objects.count() == 0


def test_create_node_name_too_long_400(api_client):
    assert_error(post_node(api_client, {"name": "x" * 101}), 400)

    assert Node.objects.count() == 0


def test_create_node_name_at_max_length_201(api_client):
    response = post_node(api_client, {"name": "x" * 100})

    assert response.status_code == 201


def test_create_node_trims_whitespace(api_client):
    response = post_node(api_client, {"name": "  A  "})

    assert response.status_code == 201
    assert response.json()["name"] == "A"
    assert Node.objects.get().name == "A"


def test_create_node_duplicate_after_trim_400(api_client):
    post_node(api_client, {"name": "A"})

    assert_error(post_node(api_client, {"name": " A "}), 400)


def test_create_node_malformed_json_400(api_client):
    response = api_client.post("/nodes", data="{not json", content_type="application/json")

    assert_error(response, 400)


def test_create_node_body_not_an_object_400(api_client):
    assert_error(post_node(api_client, ["A"]), 400)


def test_nodes_unsupported_method_405(api_client):
    assert_error(api_client.put("/nodes", {"name": "A"}, format="json"), 405)


def test_unknown_url_returns_json_404(api_client):
    assert_error(api_client.get("/no-such-endpoint"), 404)


def test_create_node_integrity_race_400(api_client):
    # Two concurrent requests can both pass validation; the DB unique constraint then fires.
    from unittest.mock import patch

    from django.db import IntegrityError

    with patch("routing.models.Node.save", side_effect=IntegrityError("duplicate")):
        response = post_node(api_client, {"name": "RaceNode"})

    assert_error(response, 400)


# --- GET /nodes ---------------------------------------------------------------------------


def test_list_nodes_empty(api_client):
    response = api_client.get("/nodes")

    assert response.status_code == 200
    assert response.json() == []


def test_list_nodes_returns_all(api_client, make_node):
    a, b, c = make_node("A"), make_node("B"), make_node("C")

    response = api_client.get("/nodes")

    assert response.status_code == 200
    assert response.json() == [
        {"id": a.id, "name": "A"},
        {"id": b.id, "name": "B"},
        {"id": c.id, "name": "C"},
    ]
