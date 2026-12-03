from unittest.mock import patch

import pytest
from django.db import IntegrityError

from routing.models import Edge
from tests.helpers import assert_error

pytestmark = pytest.mark.django_db


def post_edge(client, payload):
    return client.post("/edges", payload, format="json")


@pytest.fixture
def ab(make_node):
    """Nodes A and B; A is created first so it has the lower id."""
    return make_node("A"), make_node("B")


def test_create_edge_returns_201(api_client, ab):
    response = post_edge(api_client, {"source": "A", "destination": "B", "latency": 12.5})

    assert response.status_code == 201
    edge = Edge.objects.get()
    assert response.json() == {"id": edge.id, "source": "A", "destination": "B", "latency": 12.5}


@pytest.mark.parametrize("source, destination", [("A", "B"), ("B", "A")])
def test_create_edge_either_order_stored_canonically(api_client, ab, source, destination):
    a, b = ab

    response = post_edge(api_client, {"source": source, "destination": destination, "latency": 5})

    assert response.status_code == 201
    edge = Edge.objects.get()
    assert (edge.node_a_id, edge.node_b_id) == (a.id, b.id)


def test_create_edge_response_echoes_submitted_order(api_client, ab):
    response = post_edge(api_client, {"source": "B", "destination": "A", "latency": 5})

    assert response.status_code == 201
    assert response.json()["source"] == "B"
    assert response.json()["destination"] == "A"


def test_create_edge_integer_latency_accepted(api_client, ab):
    response = post_edge(api_client, {"source": "A", "destination": "B", "latency": 10})

    assert response.status_code == 201
    assert response.json()["latency"] == 10


def test_create_edge_trims_node_names(api_client, ab):
    response = post_edge(api_client, {"source": " A ", "destination": "B  ", "latency": 1})

    assert response.status_code == 201
    assert Edge.objects.count() == 1


def test_create_edge_duplicate_400(api_client, ab):
    post_edge(api_client, {"source": "A", "destination": "B", "latency": 5})

    message = assert_error(
        post_edge(api_client, {"source": "A", "destination": "B", "latency": 9}), 400
    )

    assert "already exists" in message
    assert Edge.objects.count() == 1


def test_create_edge_reverse_duplicate_400(api_client, ab):
    post_edge(api_client, {"source": "A", "destination": "B", "latency": 5})

    message = assert_error(
        post_edge(api_client, {"source": "B", "destination": "A", "latency": 9}), 400
    )

    assert "already exists" in message
    assert Edge.objects.count() == 1


@pytest.mark.parametrize("missing", ["source", "destination", "latency"])
def test_create_edge_missing_field_400(api_client, ab, missing):
    payload = {"source": "A", "destination": "B", "latency": 5}
    del payload[missing]

    message = assert_error(post_edge(api_client, payload), 400)

    assert missing in message
    assert Edge.objects.count() == 0


@pytest.mark.parametrize("latency", [0, 0.0, -1, -0.5])
def test_create_edge_latency_not_positive_400(api_client, ab, latency):
    assert_error(post_edge(api_client, {"source": "A", "destination": "B", "latency": latency}), 400)

    assert Edge.objects.count() == 0


@pytest.mark.parametrize("latency", ["12.5", "abc", True, False, None, [1], {"ms": 1}])
def test_create_edge_latency_not_number_400(api_client, ab, latency):
    assert_error(post_edge(api_client, {"source": "A", "destination": "B", "latency": latency}), 400)

    assert Edge.objects.count() == 0


@pytest.mark.parametrize("latency", [1e12, 10000000, 1.2345])
def test_create_edge_latency_out_of_range_or_too_precise_400(api_client, ab, latency):
    # Stored as DECIMAL(10, 3): at most 7 integer digits and 3 decimal places.
    assert_error(post_edge(api_client, {"source": "A", "destination": "B", "latency": latency}), 400)

    assert Edge.objects.count() == 0


def test_create_edge_unknown_source_400(api_client, ab):
    message = assert_error(
        post_edge(api_client, {"source": "Nope", "destination": "B", "latency": 5}), 400
    )

    assert "Nope" in message


def test_create_edge_unknown_destination_400(api_client, ab):
    message = assert_error(
        post_edge(api_client, {"source": "A", "destination": "Nope", "latency": 5}), 400
    )

    assert "Nope" in message


def test_create_edge_node_lookup_is_case_sensitive_400(api_client, ab):
    assert_error(post_edge(api_client, {"source": "a", "destination": "B", "latency": 5}), 400)


def test_create_edge_self_loop_400(api_client, ab):
    message = assert_error(
        post_edge(api_client, {"source": "A", "destination": "A", "latency": 5}), 400
    )

    assert "itself" in message
    assert Edge.objects.count() == 0


@pytest.mark.parametrize("name", [123, None, True, ["A"]])
def test_create_edge_node_name_not_string_400(api_client, ab, name):
    assert_error(post_edge(api_client, {"source": name, "destination": "B", "latency": 5}), 400)


def test_create_edge_malformed_json_400(api_client, ab):
    response = api_client.post("/edges", data="{nope", content_type="application/json")

    assert_error(response, 400)


def test_create_edge_integrity_race_400(api_client, ab):
    # Two concurrent requests can both pass the duplicate check; the unique constraint then fires.
    with patch("routing.models.Edge.save", side_effect=IntegrityError("duplicate")):
        response = post_edge(api_client, {"source": "A", "destination": "B", "latency": 5})

    assert_error(response, 400)
    assert Edge.objects.count() == 0


# --- GET /edges ---------------------------------------------------------------------------


def test_list_edges_empty(api_client):
    response = api_client.get("/edges")

    assert response.status_code == 200
    assert response.json() == []


def test_list_edges_returns_all(api_client, g1_db):
    response = api_client.get("/edges")

    assert response.status_code == 200
    edges = list(Edge.objects.order_by("id"))
    assert response.json() == [
        {"id": edges[0].id, "source": "A", "destination": "B", "latency": 10.0},
        {"id": edges[1].id, "source": "B", "destination": "D", "latency": 13.4},
        {"id": edges[2].id, "source": "A", "destination": "D", "latency": 30.0},
        {"id": edges[3].id, "source": "B", "destination": "C", "latency": 10.1},
    ]


def test_list_edges_is_a_single_query(api_client, g1_db, django_assert_num_queries):
    with django_assert_num_queries(1):
        api_client.get("/edges")
