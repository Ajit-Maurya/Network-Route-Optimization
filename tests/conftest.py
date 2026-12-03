import pytest


def make_graph(edges, nodes=()):
    """Build a bidirectional adjacency dict: {node: [(neighbour, latency), ...]}.

    `nodes` adds isolated nodes that have no edges.
    """
    graph = {node: [] for node in nodes}
    for a, b, latency in edges:
        graph.setdefault(a, []).append((b, latency))
        graph.setdefault(b, []).append((a, latency))
    return graph


@pytest.fixture
def G1():
    """Reference graph from the TDD plan. A->D is 23.4 via B, beating the direct 30.0."""
    return make_graph(
        [("A", "B", 10.0), ("B", "D", 13.4), ("A", "D", 30.0), ("B", "C", 10.1)],
        nodes=["E"],
    )


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient

    return APIClient()


@pytest.fixture
def make_node(db):
    from routing.models import Node

    def _make_node(name):
        return Node.objects.create(name=name)

    return _make_node
