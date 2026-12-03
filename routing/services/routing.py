from routing.models import Edge, Node


def build_graph():
    """Load the whole network as an adjacency dict keyed by node id.

    Shape: ``{node_id: [(neighbour_id, latency), ...]}``. Edges are stored once but the
    links are undirected, so each edge is added under both of its nodes. Nodes without
    edges are kept with an empty list. Uses two queries regardless of graph size.
    """
    graph = {node_id: [] for node_id in Node.objects.values_list("id", flat=True)}

    for node_a_id, node_b_id, latency in Edge.objects.values_list("node_a_id", "node_b_id", "latency"):
        latency = float(latency)
        # setdefault: a node and edge created between the two queries must not cause a KeyError.
        graph.setdefault(node_a_id, []).append((node_b_id, latency))
        graph.setdefault(node_b_id, []).append((node_a_id, latency))

    return graph
