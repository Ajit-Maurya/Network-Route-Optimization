"""Shortest-path search over a weighted, undirected graph.

Pure Python: this module must not import Django so it can be tested without a database.

Graph shape: ``{node: [(neighbour, latency), ...]}``. Nodes can be any hashable,
orderable key (names in tests, ids in production). For an undirected graph each edge
appears under both of its endpoints.
"""
import heapq

# Distances are rounded at every step so float noise (0.1 + 0.2) cannot make two
# genuinely equal-cost paths look different and break deterministic tie-breaking.
_WORKING_PRECISION = 6
# Reported totals match the 3-decimal latency stored in the database.
_RESULT_PRECISION = 3


def dijkstra(graph, start, end):
    """Return ``(total_latency, path)`` for the cheapest route, or ``None`` if unreachable.

    Raises ``KeyError`` if ``start`` or ``end`` is not in the graph.

    Ties between equal-cost paths are deterministic: heap entries are ``(distance, node)``,
    so the lower node key is settled first, and a node's predecessor only changes when a
    strictly cheaper route is found.
    """
    if start not in graph:
        raise KeyError(start)
    if end not in graph:
        raise KeyError(end)
    if start == end:
        return 0, [start]

    distance = {start: 0}
    predecessor = {}
    settled = set()
    heap = [(0, start)]

    while heap:
        current_distance, node = heapq.heappop(heap)
        if node in settled:
            continue  # stale entry: this node was already settled at a lower cost
        settled.add(node)

        if node == end:
            return round(current_distance, _RESULT_PRECISION), _build_path(predecessor, start, end)

        for neighbour, latency in graph[node]:
            if neighbour in settled:
                continue
            candidate = round(current_distance + latency, _WORKING_PRECISION)
            if neighbour not in distance or candidate < distance[neighbour]:
                distance[neighbour] = candidate
                predecessor[neighbour] = node
                heapq.heappush(heap, (candidate, neighbour))

    return None


def _build_path(predecessor, start, end):
    path = [end]
    while path[-1] != start:
        path.append(predecessor[path[-1]])
    path.reverse()
    return path
