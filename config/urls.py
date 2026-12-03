from django.urls import include, path

urlpatterns = [
    path("", include("routing.urls")),
]

handler404 = "routing.views.not_found"
