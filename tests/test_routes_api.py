from decimal import Decimal

import pytest

from routing.models import RouteQuery
from tests.helpers import assert_error

pytestmark = pytest.mark.django_db


def post_route(client, source, destination):
    return client.post("/routes/shortest", {"source": source, "destination": destination}, format="json")


# --- successful lookups ---------------------------------------------------------------


def test_shortest_returns_200_with_path(api_client, g1_db):
    response = post_route(api_client, "A", "D")

    assert response.status_code == 200
    assert response.json() == {"total_latency": 23.4, "path": ["A", "B", "D"]}


def test_shortest_reverse_direction(api_client, g1_db):
    response = post_route(api_client, "D", "A")

    assert response.status_code == 200
    assert response.json() == {"total_latency": 23.4, "path": ["D", "B", "A"]}


def test_shortest_direct_neighbours(api_client, g1_db):
    response = post_route(api_client, "B", "C")

    assert response.status_code == 200
    assert response.json() == {"total_latency": 10.1, "path": ["B", "C"]}


def test_shortest_same_node_200(api_client, g1_db):
    response = post_route(api_client, "A", "A")

    assert response.status_code == 200
    assert response.json() == {"total_latency": 0, "path": ["A"]}


def test_shortest_trims_node_names(api_client, g1_db):
    response = post_route(api_client, " A ", "D  ")

    assert response.status_code == 200
    assert response.json()["path"] == ["A", "B", "D"]
    assert (RouteQuery.objects.get().source, RouteQuery.objects.get().destination) == ("A", "D")


# --- no path / unknown nodes ----------------------------------------------------------


def test_shortest_no_path_404(api_client, g1_db):
    message = assert_error(post_route(api_client, "A", "E"), 404)

    assert message == "No path exists between A and E"


@pytest.mark.parametrize(
    "source, destination, unknown",
    [("Nope", "D", ["Nope"]), ("A", "Nope", ["Nope"]), ("X", "Y", ["X", "Y"])],
    ids=["unknown_source", "unknown_destination", "both_unknown"],
)
def test_shortest_unknown_node_400(api_client, g1_db, source, destination, unknown):
    message = assert_error(post_route(api_client, source, destination), 400)

    assert all(name in message for name in unknown)


def test_shortest_node_lookup_is_case_sensitive(api_client, g1_db):
    assert_error(post_route(api_client, "a", "D"), 400)


# --- invalid bodies: 400 and nothing is logged ---------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        {"destination": "D"},
        {"source": "A"},
        {},
        {"source": "", "destination": "D"},
        {"source": "   ", "destination": "D"},
        {"source": 123, "destination": "D"},
        {"source": "A", "destination": None},
        {"source": ["A"], "destination": "D"},
        {"source": "x" * 101, "destination": "D"},
    ],
    ids=[
        "missing_source",
        "missing_destination",
        "empty_body",
        "empty_source",
        "blank_source",
        "numeric_source",
        "null_destination",
        "list_source",
        "source_too_long",
    ],
)
def test_shortest_invalid_body_400_and_not_logged(api_client, g1_db, payload):
    assert_error(api_client.post("/routes/shortest", payload, format="json"), 400)

    assert RouteQuery.objects.count() == 0


def test_shortest_malformed_json_400_and_not_logged(api_client, g1_db):
    response = api_client.post("/routes/shortest", data="{nope", content_type="application/json")

    assert_error(response, 400)
    assert RouteQuery.objects.count() == 0


def test_shortest_unsupported_method_405(api_client, g1_db):
    assert_error(api_client.get("/routes/shortest"), 405)


# --- every lookup that reaches the algorithm is logged ---------------------------------


def test_shortest_success_logged(api_client, g1_db):
    post_route(api_client, "A", "D")

    row = RouteQuery.objects.get()
    assert (row.source, row.destination, row.status) == ("A", "D", "success")
    assert row.total_latency == Decimal("23.4")
    assert row.path == ["A", "B", "D"]
    assert row.error is None
    assert row.created_at is not None


def test_shortest_same_node_logged_as_success(api_client, g1_db):
    post_route(api_client, "A", "A")

    row = RouteQuery.objects.get()
    assert (row.status, row.total_latency, row.path) == ("success", Decimal("0"), ["A"])


def test_shortest_no_path_logged(api_client, g1_db):
    post_route(api_client, "A", "E")

    row = RouteQuery.objects.get()
    assert (row.source, row.destination, row.status) == ("A", "E", "no_path")
    assert row.total_latency is None
    assert row.path is None
    assert row.error == "No path exists between A and E"


def test_shortest_unknown_node_logged(api_client, g1_db):
    post_route(api_client, "A", "Nope")

    row = RouteQuery.objects.get()
    assert (row.source, row.destination, row.status) == ("A", "Nope", "error")
    assert "Nope" in row.error
    assert row.total_latency is None
    assert row.path is None


def test_shortest_each_call_adds_one_row(api_client, g1_db):
    post_route(api_client, "A", "D")
    post_route(api_client, "A", "E")
    post_route(api_client, "A", "Nope")

    assert list(RouteQuery.objects.order_by("id").values_list("status", flat=True)) == [
        "success",
        "no_path",
        "error",
    ]


@pytest.mark.django_db(transaction=True)
def test_shortest_log_survives_error_response(api_client, g1_db):
    # Runs without the usual test-wrapping transaction, so a request-level rollback
    # (e.g. ATOMIC_REQUESTS) would genuinely erase the log row.
    response = post_route(api_client, "A", "Nope")

    assert response.status_code == 400
    assert RouteQuery.objects.filter(status="error").count() == 1


# --- the graph is read fresh on every call --------------------------------------------


def test_shortest_uses_updated_graph(api_client, g1_db, make_edge):
    assert post_route(api_client, "A", "E").status_code == 404

    make_edge(g1_db["D"], g1_db["E"], 1.5)

    response = post_route(api_client, "A", "E")
    assert response.status_code == 200
    assert response.json() == {"total_latency": 24.9, "path": ["A", "B", "D", "E"]}


def test_shortest_after_node_delete(api_client, g1_db):
    g1_db["B"].delete()

    rerouted = post_route(api_client, "A", "D")
    assert rerouted.status_code == 200
    assert rerouted.json() == {"total_latency": 30.0, "path": ["A", "D"]}

    assert_error(post_route(api_client, "A", "C"), 404)  # C was only reachable through B
    assert_error(post_route(api_client, "A", "B"), 400)  # B no longer exists


def test_shortest_node_deleted_mid_request_400_and_logged(api_client, g1_db):
    # The nodes exist at lookup time but are gone when the graph is loaded.
    from unittest.mock import patch

    with patch("routing.services.routing.build_graph", return_value={}):
        response = post_route(api_client, "A", "D")

    message = assert_error(response, 400)
    assert "no longer exists" in message
    row = RouteQuery.objects.get()
    assert row.status == "error" and "no longer exists" in row.error
