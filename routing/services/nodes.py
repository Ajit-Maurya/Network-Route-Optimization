from routing.models import Node

from .errors import ServiceError


def lookup_nodes(*names):
    """Return ``{name: Node}`` for the given node names.

    Raises ``ServiceError`` (400) naming every name that does not exist.
    """
    unique_names = list(dict.fromkeys(names))
    found = {node.name: node for node in Node.objects.filter(name__in=unique_names)}

    missing = [name for name in unique_names if name not in found]
    if missing:
        quoted = ", ".join(f"'{name}'" for name in missing)
        if len(missing) == 1:
            raise ServiceError(f"Node {quoted} does not exist.")
        raise ServiceError(f"Nodes {quoted} do not exist.")

    return found
