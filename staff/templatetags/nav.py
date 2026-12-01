from django import template
from django.middleware.csrf import get_token
from staff.roles import get_role

register = template.Library()

# (label, url, roles that may see it)
NAV = [
    ("Dashboard", "/dashboard/", "manager"),
    ("Reservations", "/reservations/", "manager waiter customer"),
    ("Menu", "/menu/", "manager waiter chef customer"),
    ("Orders & kitchen", "/orders/", "manager waiter chef"),
    ("Billing", "/billing/", "manager waiter customer"),
    ("Inventory", "/inventory/", "manager chef"),
    ("Staff & shifts", "/staff/", "manager"),
    ("Reports", "/reports/", "manager"),
    ("Add employee", "/add-employee/", "manager"),
]


@register.inclusion_tag("sidebar.html", takes_context=True)
def sidebar(context):
    request = context["request"]
    role = get_role(request.user)
    links = [{"label": l, "url": u, "on": request.path.startswith(u)} for l, u, r in NAV if role in r.split()]
    name = request.user.first_name or request.user.email
    return {"links": links, "role": role, "name": name, "csrf_token": get_token(request)}
