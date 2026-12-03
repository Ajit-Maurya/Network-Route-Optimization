from decimal import Decimal

import pytest

from routing.models import Edge, Node, RouteQuery
from tests.helpers import assert_error

pytestmark = pytest.mark.django_db


def route(client, source, destination):
    return client.post("/routes/shortest", {"source": source, "destination": destination}, format="json")


# --- DELETE /nodes/{id} -----------------------------------------------------------------


def test_delete_node_204(api_client, make_node):
    node = make_node("A")

    response = api_client.delete(f"/nodes/{node.id}")

    assert response.status_code == 204
    assert response.content == b""
    assert not Node.objects.filter(id=node.id).exists()


def test_delete_node_cascades_edges(api_client, g1_db):
    # B touches A-B, B-D and B-C; only A-D does not involve B.
    response = api_client.delete(f"/nodes/{g1_db['B'].id}")

    assert response.status_code == 204
    remaining = Edge.objects.get()
    assert {remaining.node_a.name, remaining.node_b.name} == {"A", "D"}
    assert Node.objects.count() == 4


def test_delete_node_not_found_404(api_client):
    message = assert_error(api_client.delete("/nodes/9999"), 404)

    assert message == "Node 9999 does not exist."


def test_delete_node_twice_second_is_404(api_client, make_node):
    node = make_node("A")
    assert api_client.delete(f"/nodes/{node.id}").status_code == 204

    assert_error(api_client.delete(f"/nodes/{node.id}"), 404)


def test_delete_node_non_numeric_id_404(api_client):
    assert_error(api_client.delete("/nodes/abc"), 404)


def test_delete_node_keeps_history(api_client, g1_db):
    route(api_client, "A", "D")
    route(api_client, "B", "C")
    before = list(RouteQuery.objects.order_by("id").values())

    assert api_client.delete(f"/nodes/{g1_db['B'].id}").status_code == 204

    assert not Node.objects.filter(name="B").exists()
    assert list(RouteQuery.objects.order_by("id").values()) == before
    assert len(before) == 2


def test_delete_node_then_route_through_it_is_400(api_client, g1_db):
    api_client.delete(f"/nodes/{g1_db['B'].id}")

    assert_error(route(api_client, "A", "B"), 400)


# --- DELETE /edges/{id} -----------------------------------------------------------------


def test_delete_edge_204(api_client, make_node, make_edge):
    edge = make_edge(make_node("A"), make_node("B"), 5)

    response = api_client.delete(f"/edges/{edge.id}")

    assert response.status_code == 204
    assert response.content == b""
    assert not Edge.objects.filter(id=edge.id).exists()


def test_delete_edge_removes_both_directions(api_client, make_node, make_edge):
    edge = make_edge(make_node("X"), make_node("Y"), 5)
    assert route(api_client, "X", "Y").status_code == 200
    assert route(api_client, "Y", "X").status_code == 200

    api_client.delete(f"/edges/{edge.id}")

    assert route(api_client, "X", "Y").status_code == 404
    assert route(api_client, "Y", "X").status_code == 404


def test_delete_edge_keeps_nodes(api_client, make_node, make_edge):
    edge = make_edge(make_node("A"), make_node("B"), 5)

    assert api_client.delete(f"/edges/{edge.id}").status_code == 204

    assert Edge.objects.count() == 0
    assert Node.objects.count() == 2


def test_delete_edge_leaves_other_edges(api_client, g1_db):
    a_b = Edge.objects.get(node_a=g1_db["A"], node_b=g1_db["B"])

    api_client.delete(f"/edges/{a_b.id}")

    assert Edge.objects.count() == 3
    # A can still reach B the long way round: A-D (30.0) + D-B (13.4).
    assert route(api_client, "A", "B").json() == {"total_latency": 43.4, "path": ["A", "D", "B"]}


def test_delete_edge_not_found_404(api_client):
    message = assert_error(api_client.delete("/edges/9999"), 404)

    assert message == "Edge 9999 does not exist."


def test_delete_edge_non_numeric_id_404(api_client):
    assert_error(api_client.delete("/edges/abc"), 404)


def test_delete_edge_keeps_history(api_client, make_node, make_edge):
    edge = make_edge(make_node("X"), make_node("Y"), 5)
    route(api_client, "X", "Y")
    before = list(RouteQuery.objects.values())

    assert api_client.delete(f"/edges/{edge.id}").status_code == 204

    assert Edge.objects.count() == 0
    assert list(RouteQuery.objects.values()) == before
    assert len(before) == 1


@pytest.mark.parametrize("path", ["/nodes/1", "/edges/1"])
def test_item_url_only_allows_delete_405(api_client, make_node, make_edge, path):
    assert_error(api_client.get(path), 405)
