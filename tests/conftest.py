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


@pytest.fixture
def make_edge(db):
    from decimal import Decimal

    from routing.models import Edge

    def _make_edge(node_x, node_y, latency):
        """Create an edge between two Node instances, in canonical (lower id first) order."""
        node_a, node_b = sorted((node_x, node_y), key=lambda node: node.id)
        return Edge.objects.create(node_a=node_a, node_b=node_b, latency=Decimal(str(latency)))

    return _make_edge


@pytest.fixture
def g1_db(make_node, make_edge):
    """The reference graph G1 stored in the database. Returns {name: Node}."""
    nodes = {name: make_node(name) for name in "ABCDE"}
    for a, b, latency in [("A", "B", 10.0), ("B", "D", 13.4), ("A", "D", 30.0), ("B", "C", 10.1)]:
        make_edge(nodes[a], nodes[b], latency)
    return nodes
