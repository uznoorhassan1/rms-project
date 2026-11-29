from django.urls import path
from . import views

urlpatterns = [
    path("", views.bills, name="bills"),
    path("<int:order_id>/", views.bill, name="bill"),
]
