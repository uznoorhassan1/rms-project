from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import include, path
from staff import pages, views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", views.RoleLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("signup/", views.signup, name="signup"),
    path("add-employee/", views.add_employee, name="add_employee"),
    path("assistant/", views.assistant, name="assistant"),
    path("dashboard/", pages.dashboard, name="dashboard"),
    path("staff/", pages.staff_page, name="staff_page"),
    path("staff/<int:pk>/active/", pages.set_active, name="set_active"),
    path("reports/", pages.reports, name="reports"),
    # One line per module. Each owner only edits their own app's urls.py, never this file.
    path("reservations/", include("floor.urls")),    # Member 2
    path("menu/", include("menu.urls")),             # Member 3
    path("orders/", include("orders.urls")),         # Member 3
    path("billing/", include("billing.urls")),       # Member 4
    path("inventory/", include("inventory.urls")),   # Member 4
    path("", pages.home, name="home"),
]
