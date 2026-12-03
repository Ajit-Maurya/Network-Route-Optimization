"""Pure-algorithm tests for Dijkstra. No database, no Django."""
from collections import Counter

import pytest

from routing.services.graph import dijkstra
from tests.conftest import make_graph


def test_dijkstra_single_edge_returns_latency_and_path():
    graph = make_graph([("A", "B", 5.0)])

    assert dijkstra(graph, "A", "B") == (5.0, ["A", "B"])


def test_dijkstra_multi_hop_beats_direct_edge(G1):
    assert dijkstra(G1, "A", "D") == (23.4, ["A", "B", "D"])


def test_dijkstra_bidirectional_reverse_query(G1):
    assert dijkstra(G1, "D", "A") == (23.4, ["D", "B", "A"])


def test_dijkstra_no_path_returns_none(G1):
    assert dijkstra(G1, "A", "E") is None


def test_dijkstra_start_equals_end_returns_zero_and_single_node_path(G1):
    assert dijkstra(G1, "A", "A") == (0, ["A"])


def test_dijkstra_disconnected_components_return_none_across_them():
    graph = make_graph([("A", "B", 1.0), ("C", "D", 1.0)])

    assert dijkstra(graph, "A", "D") is None
    assert dijkstra(graph, "C", "B") is None
    assert dijkstra(graph, "A", "B") == (1.0, ["A", "B"])


def test_dijkstra_equal_cost_paths_pick_lower_node_deterministically():
    # S->X->T and S->Y->T both cost 2.0; the lower node key (X) must always win,
    # regardless of the order edges were declared in.
    edges = [("S", "X", 1.0), ("S", "Y", 1.0), ("X", "T", 1.0), ("Y", "T", 1.0)]

    forward = dijkstra(make_graph(edges), "S", "T")
    backward = dijkstra(make_graph(list(reversed(edges))), "S", "T")

    assert forward == backward == (2.0, ["S", "X", "T"])


@pytest.mark.parametrize("start, end", [("Z", "A"), ("A", "Z")])
def test_dijkstra_node_not_in_graph_raises_key_error(start, end):
    graph = make_graph([("A", "B", 1.0)])

    with pytest.raises(KeyError):
        dijkstra(graph, start, end)


def test_dijkstra_float_latencies_sum_correctly_rounded_to_three_places():
    # Plain float addition gives 0.30000000000000004; totals are rounded to 3 dp.
    graph = make_graph([("A", "B", 0.1), ("B", "C", 0.2)])

    total, path = dijkstra(graph, "A", "C")

    assert total == 0.3
    assert path == ["A", "B", "C"]


def test_dijkstra_cycle_does_not_loop_forever():
    graph = make_graph([("A", "B", 1.0), ("B", "C", 1.0), ("A", "C", 1.0)])

    assert dijkstra(graph, "A", "C") == (1.0, ["A", "C"])
    assert dijkstra(graph, "B", "B") == (0, ["B"])


class _CountingGraph(dict):
    """Counts how often each node's neighbour list is expanded."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.expansions = Counter()

    def __getitem__(self, node):
        self.expansions[node] += 1
        return super().__getitem__(node)


def test_dijkstra_stale_heap_entries_ignored():
    # B is first pushed with cost 10 (direct) and later with cost 2 (via C).
    # The stale (10, B) heap entry must be skipped, so B is expanded only once.
    graph = _CountingGraph(
        make_graph([("A", "B", 10.0), ("A", "C", 1.0), ("C", "B", 1.0), ("B", "D", 1.0)])
    )

    result = dijkstra(graph, "A", "D")

    assert result == (3.0, ["A", "C", "B", "D"])
    assert max(graph.expansions.values()) == 1


def test_dijkstra_handles_a_large_graph():
    # A 5,000-node chain with a shortcut: no recursion, no quadratic blow-up.
    size = 5000
    edges = [(i, i + 1, 1.0) for i in range(size - 1)]
    edges.append((0, size - 1, 10.0))
    graph = make_graph(edges)

    assert dijkstra(graph, 0, size - 1) == (10.0, [0, size - 1])
    assert dijkstra(graph, 0, size - 2) == (11.0, [0, size - 1, size - 2])
