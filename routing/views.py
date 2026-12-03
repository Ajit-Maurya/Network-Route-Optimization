from django.http import JsonResponse
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import EdgeCreateSerializer, NodeSerializer
from .services.edges import create_edge


class NodeListCreateView(generics.CreateAPIView):
    serializer_class = NodeSerializer


class EdgeListCreateView(APIView):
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


def not_found(request, exception=None):
    """JSON 404 for URLs that match no route, so clients never receive an HTML page."""
    return JsonResponse({"error": "Not found."}, status=404)
