"""Boundary, robustness and query-count tests that cut across endpoints."""
from decimal import Decimal
from unittest.mock import patch

import pytest
from rest_framework.exceptions import APIException
from rest_framework.test import APIClient

from routing.exceptions import custom_exception_handler
from routing.models import Edge, Node, RouteQuery
from routing.serializers import HistoryQuerySerializer
from tests.helpers import assert_error

pytestmark = pytest.mark.django_db


def post(client, url, payload):
    return client.post(url, payload, format="json")


def route(client, source, destination):
    return post(client, "/routes/shortest", {"source": source, "destination": destination})


# --- unusual but valid node names -------------------------------------------------------

UNUSUAL_NAMES = [
    "Ünïcode-服务器",
    "🚀" * 100,  # 100 four-byte characters: the maximum length in characters, not bytes
    "'; DROP TABLE routing_node; --",
    "Server A",  # internal whitespace is preserved
    "<script>alert(1)</script>",
]


@pytest.mark.parametrize("name", UNUSUAL_NAMES)
def test_unusual_node_name_round_trips(api_client, name):
    created = post(api_client, "/nodes", {"name": name})

    assert created.status_code == 201
    assert created.json()["name"] == name
    assert [node["name"] for node in api_client.get("/nodes").json()] == [name]


def test_unusual_names_work_through_edges_routes_and_history(api_client):
    first, second = UNUSUAL_NAMES[0], UNUSUAL_NAMES[2]
    post(api_client, "/nodes", {"name": first})
    post(api_client, "/nodes", {"name": second})

    assert post(api_client, "/edges", {"source": first, "destination": second, "latency": 4}).status_code == 201
    assert route(api_client, first, second).json() == {"total_latency": 4.0, "path": [first, second]}
    assert api_client.get("/routes/history", {"source": first}).json()[0]["destination"] == second
    assert Node.objects.count() == 2  # nothing was dropped


def test_node_name_trailing_newline_is_trimmed(api_client):
    response = post(api_client, "/nodes", {"name": "A\n"})

    assert response.json()["name"] == "A"


# --- latency boundaries -----------------------------------------------------------------


@pytest.mark.parametrize("latency", [0.001, 9999999.999, 1, 9999999])
def test_edge_latency_boundaries_accepted(api_client, make_node, latency):
    make_node("A"), make_node("B")

    response = post(api_client, "/edges", {"source": "A", "destination": "B", "latency": latency})

    assert response.status_code == 201
    assert response.json()["latency"] == latency


@pytest.mark.parametrize("latency", [0.0005, 1e-9, 10000000.0, -1e-9])
def test_edge_latency_just_outside_boundaries_rejected(api_client, make_node, latency):
    make_node("A"), make_node("B")

    assert_error(post(api_client, "/edges", {"source": "A", "destination": "B", "latency": latency}), 400)


def test_route_total_larger_than_a_single_edge_can_be_is_logged(api_client, make_node, make_edge):
    # Each edge fits DECIMAL(10, 3) but their sum (18,000,000) does not: the log column must hold it.
    a, b, c = make_node("A"), make_node("B"), make_node("C")
    make_edge(a, b, 9000000)
    make_edge(b, c, 9000000)

    response = route(api_client, "A", "C")

    assert response.status_code == 200
    assert response.json() == {"total_latency": 18000000.0, "path": ["A", "B", "C"]}
    assert RouteQuery.objects.get().total_latency == Decimal("18000000.000")


# --- request-level robustness -------------------------------------------------------------


def test_form_encoded_body_is_rejected_with_415(api_client):
    response = api_client.post("/nodes", {"name": "A"}, format="multipart")

    assert_error(response, 415)
    assert Node.objects.count() == 0


def test_trailing_slash_is_not_a_route(api_client):
    assert_error(api_client.get("/nodes/"), 404)


def test_unexpected_server_error_returns_json_500():
    client = APIClient(raise_request_exception=False)

    with patch("routing.views.find_shortest_route", side_effect=RuntimeError("secret detail")):
        response = client.post("/routes/shortest", {"source": "A", "destination": "B"}, format="json")

    message = assert_error(response, 500)
    assert "secret detail" not in message  # internals are never leaked


# --- query counts -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "source, destination, expected",
    [
        ("A", "D", 5),  # look up nodes, load graph (2), resolve names, insert log
        ("A", "E", 4),  # no path: no name resolution
        ("A", "A", 2),  # same node: look up nodes, insert log
        ("A", "Nope", 2),  # unknown node: look up nodes, insert log
    ],
)
def test_route_query_counts(api_client, g1_db, django_assert_max_num_queries, source, destination, expected):
    with django_assert_max_num_queries(expected):
        route(api_client, source, destination)


def test_list_nodes_is_a_single_query(api_client, g1_db, django_assert_num_queries):
    with django_assert_num_queries(1):
        api_client.get("/nodes")


# --- small units that HTTP tests cannot reach ----------------------------------------------


def test_exception_handler_flattens_dict_detail_without_a_detail_key():
    response = custom_exception_handler(APIException({"field": ["problem one", "problem two"]}), {})

    assert response.data == {"error": "field: problem one; field: problem two"}


def test_history_date_filter_rejects_non_string_values():
    serializer = HistoryQuerySerializer(data={"date_from": 12345})

    assert not serializer.is_valid()
    assert "date_from" in serializer.errors


def test_model_string_representations(make_node, make_edge):
    a, b = make_node("A"), make_node("B")
    make_edge(a, b, 5)
    edge = Edge.objects.get()  # reload so latency has the stored 3-decimal form
    query = RouteQuery.objects.create(source="A", destination="B", status="no_path")

    assert str(a) == "A"
    assert str(edge) == f"{a.id}-{b.id} (5.000 ms)"
    assert str(query) == "A -> B [no_path]"
