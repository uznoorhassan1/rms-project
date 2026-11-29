from django.urls import path
from . import views

urlpatterns = [
    path("", views.stock, name="stock"),
    path("po/<int:pk>/status/", views.set_po_status, name="set_po_status"),
]
