from django.urls import path

from . import views

urlpatterns = [
    path("edges", views.EdgeListCreateView.as_view(), name="edges"),
    path("edges/<int:pk>", views.EdgeDetailView.as_view(), name="edge-detail"),
    path("routes/shortest", views.ShortestRouteView.as_view(), name="routes-shortest"),
    path("routes/history", views.RouteHistoryView.as_view(), name="routes-history"),
    path("nodes", views.NodeListCreateView.as_view(), name="nodes"),
    path("nodes/<int:pk>", views.NodeDetailView.as_view(), name="node-detail"),
]
