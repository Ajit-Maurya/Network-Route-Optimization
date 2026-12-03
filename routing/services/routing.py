from routing.models import Edge, Node, RouteQuery

from .errors import ServiceError
from .graph import dijkstra
from .nodes import lookup_nodes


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


def find_shortest_route(source, destination):
    """Return ``(total_latency, path_of_names)`` for the lowest-latency route.

    Every call that gets this far is recorded as a ``RouteQuery``. Raises ``ServiceError``:
    400 when a node does not exist, 404 when the nodes are not connected.
    """

    def log(status, total_latency=None, path=None, error=None):
        RouteQuery.objects.create(
            source=source,
            destination=destination,
            status=status,
            total_latency=total_latency,
            path=path,
            error=error,
        )

    try:
        nodes = lookup_nodes(source, destination)
    except ServiceError as exc:
        log(RouteQuery.Status.ERROR, error=exc.message)
        raise

    if source == destination:
        log(RouteQuery.Status.SUCCESS, total_latency=0, path=[source])
        return 0, [source]

    try:
        result = dijkstra(build_graph(), nodes[source].id, nodes[destination].id)
        if result is not None:
            total_latency, id_path = result
            names = dict(Node.objects.filter(id__in=id_path).values_list("id", "name"))
            path = [names[node_id] for node_id in id_path]
    except KeyError:
        # A node was deleted between the name lookup and loading the graph.
        message = f"A node on the route between '{source}' and '{destination}' no longer exists."
        log(RouteQuery.Status.ERROR, error=message)
        raise ServiceError(message) from None

    if result is None:
        message = f"No path exists between {source} and {destination}"
        log(RouteQuery.Status.NO_PATH, error=message)
        raise ServiceError(message, status=404)

    log(RouteQuery.Status.SUCCESS, total_latency=total_latency, path=path)
    return total_latency, path
