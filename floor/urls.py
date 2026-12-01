from django.urls import path
from . import views

urlpatterns = [
    path("", views.reservations, name="reservations"),
    path("<int:pk>/status/", views.set_status, name="set_status"),
]
