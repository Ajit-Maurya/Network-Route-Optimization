import pytest

from routing.services.routing import build_graph

pytestmark = pytest.mark.django_db


def normalised(graph):
    """Neighbour order is not part of the contract, so compare sorted lists."""
    return {node: sorted(neighbours) for node, neighbours in graph.items()}


def test_build_graph_both_directions(make_node, make_edge):
    a, b = make_node("A"), make_node("B")
    make_edge(a, b, 5.0)

    graph = build_graph()

    assert graph == {a.id: [(b.id, 5.0)], b.id: [(a.id, 5.0)]}


def test_build_graph_includes_isolated_nodes(g1_db):
    graph = build_graph()

    assert graph[g1_db["E"].id] == []


def test_build_graph_loads_g1(g1_db):
    a, b, c, d, e = (g1_db[name].id for name in "ABCDE")

    graph = build_graph()

    assert normalised(graph) == {
        a: [(b, 10.0), (d, 30.0)],
        b: sorted([(a, 10.0), (d, 13.4), (c, 10.1)]),
        c: [(b, 10.1)],
        d: sorted([(b, 13.4), (a, 30.0)]),
        e: [],
    }


def test_build_graph_latencies_are_floats(g1_db):
    graph = build_graph()

    latencies = [latency for neighbours in graph.values() for _, latency in neighbours]
    assert latencies and all(type(latency) is float for latency in latencies)


def test_build_graph_empty_db_returns_empty_dict(db):
    assert build_graph() == {}


def test_build_graph_query_count(g1_db, django_assert_max_num_queries):
    with django_assert_max_num_queries(2):
        build_graph()


def test_build_graph_tolerates_edge_to_node_created_mid_load(db):
    # A node + edge created between the two queries would otherwise raise KeyError.
    from decimal import Decimal
    from unittest.mock import patch

    rows = [(901, 902, Decimal("4.500"))]
    with patch("routing.services.routing.Edge.objects") as edges:
        edges.values_list.return_value = rows

        graph = build_graph()

    assert graph == {901: [(902, 4.5)], 902: [(901, 4.5)]}
