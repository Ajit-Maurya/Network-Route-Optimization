from django.urls import path

from . import views

urlpatterns = [
    path("edges", views.EdgeListCreateView.as_view(), name="edges"),
    path("routes/shortest", views.ShortestRouteView.as_view(), name="routes-shortest"),
    path("nodes", views.NodeListCreateView.as_view(), name="nodes"),
]
