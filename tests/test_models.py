from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from routing.models import Edge, Node, RouteQuery

pytestmark = pytest.mark.django_db


def _nodes(*names):
    """Create nodes in the given order; ids therefore increase left to right."""
    return [Node.objects.create(name=name) for name in names]


def _create_edge(node_a, node_b, latency="1.0"):
    # Wrapped in its own savepoint so a rejected insert doesn't poison the test transaction.
    with transaction.atomic():
        return Edge.objects.create(node_a=node_a, node_b=node_b, latency=Decimal(latency))


def test_node_name_unique():
    Node.objects.create(name="A")

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Node.objects.create(name="A")


def test_node_name_is_case_sensitive():
    # MySQL's default collation would treat these as duplicates and match both on lookup.
    Node.objects.create(name="ServerA")
    Node.objects.create(name="servera")

    assert Node.objects.count() == 2
    assert Node.objects.filter(name="ServerA").count() == 1


def test_edge_unique_pair():
    a, b = _nodes("A", "B")
    _create_edge(a, b)

    with pytest.raises(IntegrityError):
        _create_edge(a, b, "2.0")


def test_edge_latency_zero_rejected():
    a, b = _nodes("A", "B")

    with pytest.raises(IntegrityError):
        _create_edge(a, b, "0")


def test_edge_latency_negative_rejected():
    a, b = _nodes("A", "B")

    with pytest.raises(IntegrityError):
        _create_edge(a, b, "-1.5")


def test_edge_self_loop_rejected():
    (a,) = _nodes("A")

    with pytest.raises(IntegrityError):
        _create_edge(a, a)


def test_edge_non_canonical_order_rejected():
    # Edges are stored once with the lower node id in node_a.
    a, b = _nodes("A", "B")

    with pytest.raises(IntegrityError):
        _create_edge(b, a)


def test_node_delete_cascades_edges():
    a, b, c = _nodes("A", "B", "C")
    _create_edge(a, b)  # b on the node_b side
    _create_edge(b, c)  # b on the node_a side

    b.delete()

    assert Edge.objects.count() == 0
    assert Node.objects.count() == 2


def test_edge_delete_keeps_nodes():
    a, b = _nodes("A", "B")
    edge = _create_edge(a, b)

    edge.delete()

    assert Edge.objects.count() == 0
    assert Node.objects.count() == 2


def test_route_query_allows_null_result():
    RouteQuery.objects.create(source="A", destination="E", status="no_path")

    row = RouteQuery.objects.get()
    assert row.total_latency is None
    assert row.path is None
    assert row.error is None


def test_route_query_survives_node_delete():
    a, b = _nodes("A", "B")
    RouteQuery.objects.create(
        source="A",
        destination="B",
        status="success",
        total_latency=Decimal("10.000"),
        path=["A", "B"],
    )

    a.delete()

    row = RouteQuery.objects.get()
    assert (row.source, row.destination, row.path) == ("A", "B", ["A", "B"])
