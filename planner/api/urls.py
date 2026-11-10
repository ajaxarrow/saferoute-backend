from django.urls import path

from . import geocode, views

urlpatterns = [
    path("health/", views.health),
    path("geocode/", geocode.geocode),
]
