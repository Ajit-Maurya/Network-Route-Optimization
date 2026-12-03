from django.http import JsonResponse
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Edge, Node, RouteQuery
from .serializers import (
    EdgeCreateSerializer,
    EdgeSerializer,
    HistoryQuerySerializer,
    NodeSerializer,
    RouteQuerySerializer,
    RouteRequestSerializer,
)
from .services.edges import create_edge
from .services.errors import ServiceError
from .services.routing import find_shortest_route


def delete_or_404(model, label, pk):
    """Delete one row (cascades follow the model's FKs) or raise a 404 ServiceError."""
    deleted, _ = model.objects.filter(pk=pk).delete()
    if not deleted:
        raise ServiceError(f"{label} {pk} does not exist.", status=status.HTTP_404_NOT_FOUND)
    return Response(status=status.HTTP_204_NO_CONTENT)


class NodeListCreateView(generics.ListCreateAPIView):
    queryset = Node.objects.order_by("id")
    serializer_class = NodeSerializer


class NodeDetailView(APIView):
    def delete(self, request, pk):
        # Edges touching the node are removed by the cascade; route history is untouched.
        return delete_or_404(Node, "Node", pk)


class EdgeDetailView(APIView):
    def delete(self, request, pk):
        # Edges are undirected and stored once, so this removes both directions.
        return delete_or_404(Edge, "Edge", pk)


class EdgeListCreateView(APIView):
    def get(self, request):
        edges = Edge.objects.select_related("node_a", "node_b").order_by("id")
        return Response(EdgeSerializer(edges, many=True).data)

    def post(self, request):
        serializer = EdgeCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        edge = create_edge(data["source"], data["destination"], data["latency"])

        # Echo the nodes in the order submitted, even though storage is canonical.
        return Response(
            {
                "id": edge.id,
                "source": data["source"],
                "destination": data["destination"],
                "latency": float(edge.latency),
            },
            status=status.HTTP_201_CREATED,
        )


class ShortestRouteView(APIView):
    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        total_latency, path = find_shortest_route(data["source"], data["destination"])

        return Response({"total_latency": total_latency, "path": path})


class RouteHistoryView(APIView):
    def get(self, request):
        # .dict() (not the QueryDict) so an empty value like ?limit= is validated, not skipped.
        params = HistoryQuerySerializer(data=request.query_params.dict())
        params.is_valid(raise_exception=True)
        filters = params.validated_data

        queries = RouteQuery.objects.all()
        if "source" in filters:
            queries = queries.filter(source=filters["source"])
        if "destination" in filters:
            queries = queries.filter(destination=filters["destination"])
        if "date_from" in filters:
            queries = queries.filter(created_at__gte=filters["date_from"])
        if "date_to" in filters:
            queries = queries.filter(created_at__lte=filters["date_to"])

        queries = queries.order_by("-created_at", "-id")[: filters["limit"]]
        return Response(RouteQuerySerializer(queries, many=True).data)


def not_found(request, exception=None):
    """JSON 404 for URLs that match no route, so clients never receive an HTML page."""
    return JsonResponse({"error": "Not found."}, status=404)


def server_error(request):
    """JSON 500 for unexpected failures. The message is generic: internals are never leaked."""
    return JsonResponse({"error": "Internal server error."}, status=500)
