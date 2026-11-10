from django.urls import path

from . import plan, views

urlpatterns = [
    path("health/", views.health),
    path("plan/", plan.plan_trip),
]
