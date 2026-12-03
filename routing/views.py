from django.http import JsonResponse
from rest_framework import generics

from .serializers import NodeSerializer


class NodeListCreateView(generics.CreateAPIView):
    serializer_class = NodeSerializer


def not_found(request, exception=None):
    """JSON 404 for URLs that match no route, so clients never receive an HTML page."""
    return JsonResponse({"error": "Not found."}, status=404)
