from django.db import IntegrityError, transaction

from routing.models import Edge, Node

from .errors import ServiceError


def create_edge(source, destination, latency):
    """Create an undirected edge between two existing nodes, identified by name.

    Edges are stored once, with the lower node id in ``node_a``, so A-B and B-A are the
    same edge. Raises ``ServiceError`` (400) for a self-loop, unknown nodes or a duplicate.
    """
    if source == destination:
        raise ServiceError("A node cannot be connected to itself.")

    nodes = {node.name: node for node in Node.objects.filter(name__in=[source, destination])}
    missing = [name for name in (source, destination) if name not in nodes]
    if missing:
        quoted = ", ".join(f"'{name}'" for name in missing)
        verb = "does" if len(missing) == 1 else "do"
        raise ServiceError(f"Node{'' if len(missing) == 1 else 's'} {quoted} {verb} not exist.")

    node_a, node_b = sorted((nodes[source], nodes[destination]), key=lambda node: node.id)
    duplicate = ServiceError(f"An edge between '{source}' and '{destination}' already exists.")

    if Edge.objects.filter(node_a=node_a, node_b=node_b).exists():
        raise duplicate

    try:
        with transaction.atomic():
            return Edge.objects.create(node_a=node_a, node_b=node_b, latency=latency)
    except IntegrityError:
        # A concurrent request created the same edge after the check above.
        raise duplicate
