from django.urls import path
from . import views

urlpatterns = [
    path("", views.menu, name="menu"),
    path("<int:pk>/available/", views.set_available, name="set_available"),
]
