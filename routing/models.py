from django.db import models
from django.db.models import F, Q


class Node(models.Model):
    # Binary collation makes names case-sensitive ("ServerA" != "servera") so database
    # lookups agree with Python string equality. MySQL's default collation is case-insensitive.
    name = models.CharField(max_length=100, unique=True, db_collation="utf8mb4_bin")

    def __str__(self):
        return self.name


class Edge(models.Model):
    """An undirected link, stored once with the lower node id in ``node_a``."""

    node_a = models.ForeignKey(Node, on_delete=models.CASCADE, related_name="edges_as_a")
    node_b = models.ForeignKey(Node, on_delete=models.CASCADE, related_name="edges_as_b")
    latency = models.DecimalField(max_digits=10, decimal_places=3)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["node_a", "node_b"], name="unique_edge_pair"),
            models.CheckConstraint(condition=Q(latency__gt=0), name="edge_latency_positive"),
            # Rejects self-loops and enforces the canonical (lower id first) ordering at once.
            models.CheckConstraint(
                condition=Q(node_a_id__lt=F("node_b_id")), name="edge_nodes_canonical_order"
            ),
        ]

    def __str__(self):
        return f"{self.node_a_id}-{self.node_b_id} ({self.latency} ms)"


class RouteQuery(models.Model):
    """Log of a route lookup.

    Node names are stored as plain strings, not foreign keys: unknown-node queries must be
    logged too, and history has to survive deleting a node.
    """

    class Status(models.TextChoices):
        SUCCESS = "success"
        NO_PATH = "no_path"
        ERROR = "error"

    # Binary collation, like Node.name, so history filters are case-sensitive.
    source = models.CharField(max_length=100, db_collation="utf8mb4_bin")
    destination = models.CharField(max_length=100, db_collation="utf8mb4_bin")
    # Wider than Edge.latency (10 digits): a route sums many edges, so the total can exceed one edge's max.
    total_latency = models.DecimalField(max_digits=15, decimal_places=3, null=True, blank=True)
    path = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    error = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["source", "destination"], name="routequery_src_dst_idx"),
            models.Index(fields=["created_at"], name="routequery_created_idx"),
        ]

    def __str__(self):
        return f"{self.source} -> {self.destination} [{self.status}]"
