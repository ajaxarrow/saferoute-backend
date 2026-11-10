from django.urls import path

from . import geocode, plan, views

urlpatterns = [
    path("health/", views.health),
    path("geocode/", geocode.geocode),
    path("plan/", plan.plan_trip),
]
