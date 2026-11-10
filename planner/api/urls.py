from django.urls import path

from . import plan, routes, views

urlpatterns = [
    path("health/", views.health),
    path("plan/", plan.plan_trip),
    path("routes/", routes.preview_routes),
]
