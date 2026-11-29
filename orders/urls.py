from django.urls import path
from . import views

urlpatterns = [
    path("", views.board, name="orders"),
    path("new/", views.new_order, name="new_order"),
    path("item/<int:pk>/status/", views.set_item_status, name="set_item_status"),
]
